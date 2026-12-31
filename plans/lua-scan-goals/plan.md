# Lua scan goals

Architect reviewed `9853e623d6f737a09e2ae868193584caaacda653`. **READY FOR IMPLEMENTATION** against the [aligned outcomes](alignment.md).

## Rule contract

- Add checked `scan.azimuth(frame, left_deg, right_deg [, callout [, glass_search [, sight_left_deg, sight_right_deg [, alternate_left_deg, alternate_right_deg]]]])`. `aircraft` uses signed clockwise degrees from the nose. `world` uses true bearings with clockwise wrap. Validate finite numbers, complete pairs, positive widths up to 180°, frame-specific ranges and a short optional cancel-readback label before registering a task. Sight windows are optional aircraft-relative bounds. `glass_search` selects the existing binocular search band, defaults to enabled and does not change optic availability or belt-and-gimbal limits.
- Add a checked aircraft-relative `scan.box(left_deg, right_deg, down_deg, up_deg [, callout])` and a read-only `scan.hud_bounds()` query for the existing calibrated HUD limits. Keep box validation within the established tuning envelope and preserve existing raster spacing and reach. Mark and waypoint rules already use the checked `point.scan`; retain their ground-height, radius and OBSERV behavior.
- In `scans.lua`, supply explicit bounds for existing speech IDs. Left, ahead, right and full request −90…−30, −30…30, 30…90 and −90…90. Preserve sight-specific left/right/full windows and the alternating ahead windows −30…10 and −10…30. Clock calls use the hour's center ±15°. Named compass calls keep their ±45° task width. Keep the existing binocular-band policy for clock and named compass calls; numeric bearings enable the existing band over exactly ±15°. Numeric readback speaks the three-digit bearing. Update the Python confirmation description to match and leave report-bearing quantization intact.

## Execution

- Carry a frozen angular goal with the existing scan area and task. Reuse normal registration, admission, point-look supersession, cancellation and reset. Store initial effective bounds immediately and project the area from the current ownship position every poll. Aircraft goals rotate with heading; world goals retain their absolute center and width. Use existing area containment against believed positions. Retain the distinct legacy internal geometry used by other live callers.
- Resolve the same goal in `_active_gaze` once per poll. A single clock-wide or narrower request uses its exact center and width for the eye, never an aligned clock leg in its place. Reuse wider clock-leg sampling and ordering where compatible with bounds and existing cadence. Keep the tuned full sweep where applicable. World aim uses live aircraft attitude through existing geometry. Use the resolved span for glass candidate admission with circular membership, binocular search, and sight in-regard and fallback sweeps. Preserve existing physical masks, optic limits, scheduling, and sight window dwell. The box supplies both dimensions to the HUD raster and limits its eye look. Keep attack-run and point-scan precedence.
- Route the still-live internal target-boresight scan through the shared box execution while preserving target selection, cancellation and timed behavior. Keep unrelated report, target, point and line operations. Remove the replaced `scan.relative`, `scan.sector`, `scan.clock`, `scan.bearing` and `scan.boresight` bindings and dead Python scan-specific dispatch wrappers after migrating their callers. Audit actual references rather than deleting shared legacy helpers by name; cleanup of other migrations is separate.

## Verification

Trace shipped speech and trigger actions into task registration and actual eye, binocular and sight plans. Cover 320° through heading changes, 005° across north, angular edges, invalid pairs and ranges, relative and HUD bounds, calibrated sight windows, optic reach, mark radius, and cancel/replacement behavior. Verify bearing confirmation and unchanged report-bearing behavior. Check Lua, command map and affected subproject suites. Update the command map and fixtures if affected, and record the scoped change in BL-17.

## Decisions Requiring User Input

**Answered.**

- **U1 Answered.** Numeric bearing centers the 30° world sweep on the exact bearing.
- **U2 Answered.** Delete old APIs and wrappers whose capabilities the new APIs replace. Keep live, distinct paths.

Next action is implementation.
