# Delayed Lua triggers

Light-workflow DoD at `818ee4f4d0087bb92e37837005e4784579864179` — **PASSED**.

- Verified against main baseline `90b74ecd5`. Simulation-time delivery preserves the original actor, aircraft and radio scope. Co-due events carry forward after the tick budget in deadline order.
- The stdout follow-up prints counts with a flush for queue-full rejection and tick-budget carryover. Ordinary delivery stays quiet. Logging runs outside the queue lock. The queue limits, rejection and carryover behavior match the preceding approved revision.
- At this revision, changed-path body-layer checks passed format, lint, types, collection and 1,255 tests with 5 deselections. The focused real-sandbox, poll and radio run had 140 passes. On `1e414538`, the wider fast suite had 3,868 passes, 6 deselections and 4 expected failures; additional Lua probes covered nil, queue-full rejection, aircraft change, reload isolation and catch-up.
- BL-B95 and the API describe the behavior. Verification was offline. The tested revision is ready to integrate.
