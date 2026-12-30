## Goal check

Goal Aligner reviewed 25223df87f1344665bdf3e1aa4a95900027de52a. **ALIGNED** for a callable simulated wingman maneuver.

- E1. When called for one wingman, detach it, set its counter to zero, choose right for a positive formation right offset and left otherwise, then fire zig immediately.
- E2. Each zig requests a 20° turn to the chosen side and a 20 m climb from the wingman's current state. Each zag requests the flight lead's current course and altitude minus 10 m with a 50 m floor.
- E3. Count every leg. Separate successive legs by three simulation seconds. Zag counts 2 and 4 continue. Count 6 requests rejoin immediately after the final flight goal. A completed final turn before rejoin would require additional timing the user did not request.
- E4. Inferred from actor scope, overlapping wingmen keep independent progress. Missing data must never redirect commands to the flight.

The Lua API documents slot offsets, actor-preserving timers and absolute goals. Wingbrain commands use true heading and MSL for observed state. Using these as course and altitude is an inference. Minimal read-only access to the two aircraft's current flight values supports E2. The flight lead can differ from a wingman's assigned element lead.

The user specified a helper and two triggers. Provide an explicit callable entry for a wingman rule and verify it through the sandbox. Automatic activation and radio vocabulary need separate direction. WB-B6 retains its wider activation decisions. No blocking questions for this scope.

Next action is architecture review of state access, actor isolation and missing telemetry.
