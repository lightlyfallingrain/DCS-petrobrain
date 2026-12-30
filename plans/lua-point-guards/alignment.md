## Goal check

Goal Aligner · ALIGNED · `69a0a9bd2045c50db8da3291ae85eed24cdab1b0`

The user wants to regroup rules freely while maintaining missing-point checks in one place. Petrobrain runs in the single-player DCS World video game and controls no real hardware.

- **E1 (requested)** Any rule file can import the common `tools.lua` and use the same mark and waypoint checks. Moving a handler between files works regardless of filename order. Demonstrate reuse in both `marks.lua` and `waypoints.lua`.
- **E2 (inferred continuity)** Keep command IDs, patterns, gates, action calls and readbacks. A missing point produces one numbered refusal and stops the operation. Scans require ground height, while flying and offsets work with height pending. Waypoint zero is valid and has no incoming route leg. Keep radio-specific responses.
- **E3 (existing constraints)** Rule checks and mission reloads pick up helper edits. Preserve sandbox restrictions, instruction budgets and unrelated rules when a helper fails.

Evidence and decisions

- E1 and E3 follow from `rules/loader.py` loading files alphabetically in individual environments and `rules/sandbox.py` excluding unrestricted module loading. The requested scope needs only the common tools file.
- For E2, `marks.lua` uses `mark.exists` for offsets and flight, and bounded `mark.get` for scans. Preserve this distinction, including current out-of-range handling. `test_rule_scan_mark.py` and `test_rule_waypoints_lua.py` cover scan refusals, waypoint zero and line endpoints.

No unresolved user decisions. Next action is architecture for sandboxed reuse and regression checks.
