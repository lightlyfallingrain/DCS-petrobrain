# Delayed Lua triggers

Light-workflow DoD at `1e4145387e2875787c50cb45c3b66f44e4fe71bb` — **PASSED**.

- Verified against main baseline `90b74ecd5`. Lua delay parsing, simulation-time deadlines, actor and radio recipient retention, and dispatch from the body poll stay within the Lua rule subsystem. Co-due events carry forward after the tick budget in deadline order. The earlier loss of accepted firings is resolved.
- Ran `.claude/scripts/subproject-checks.sh body-layer --verify`. Format, lint, types and collection passed. Fast suite had 3,868 passes, 6 deselections and 4 expected failures. The focused real-sandbox, poll and radio run had 140 passes. Additional Lua probes covered nil, queue-full rejection, aircraft-change cancellation, reload isolation and catch-up.
- BL-B95 and the API describe the behavior. Verification was offline. The tested revision is ready to integrate.
