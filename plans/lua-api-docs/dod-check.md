# Lua API documentation DoD

Role — independent DoD, Codex light workflow  
Reviewed revision — `ad8e7f076b2181048fc98188ed829e8d561b74f2`  
Verdict — FAILED

The diff is eligible for light review. It adds a signature-first Markdown reference, moves API details out of the authoring guide and documents the existing Lua state lifetime. Scope is limited to two Markdown files, with no executable, configuration, performance or security changes. No milestone status change applies.

`git diff --check HEAD^ HEAD` passed. The linked trigger document exists in the tested revision. I traced the registration, helper, action and state-reader contracts to the Lua bindings and checked key results against their implementations.

- `param.hover_end()` omits the reachable `"hold"` and `"speed"` values and limits its wording to uncommanded ends. See `body-layer/src/rules/actions.py:1683`.
- `scan.relative`, `scan.sector`, `scan.clock` and `scan.boresight` all return `direction` as a string. It holds the sector label for `scan.sector` and an empty string for the other three. See `body-layer/src/belief/crew_console.py:7544`.
- `flight.set_speed_max()` omits the mode-1 `is_max` and `speed_kmh` fields. Mode 2 returns the base action result. See `body-layer/src/belief/crew_console.py:6315` and `:6730`.
- `digits(n)` truncates a fractional input toward zero before formatting. See `body-layer/src/rules/engine.py:637`.

Correct these return contracts and recheck the revised document. The verification was static because the change affects Markdown only.
