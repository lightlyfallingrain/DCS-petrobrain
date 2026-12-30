# Shared Lua rule tools

Architect · READY TO IMPLEMENT · `ab0eb129f96ea99c48d726fc979bfc2a2037a099`

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Goal and acceptance

Any rule file can use `local tools = require("tools")` at file scope. The helper is independent of declaration and filename order. Marks and waypoints share their numbered refusal. Existing actions, gates, patterns and readbacks remain stable, including waypoint zero, pending terrain height, and radio-specific replies.

## Design

1. Reserve `tools.lua` in the active rules directory for a Lua chunk that returns a table of functions. The rule loader handles the exact module name `tools`. It reads only the fixed sibling file, once per rule load, and skips it as a source of standalone registrations. An absent helper is harmless in configurations that never import it. An importing rule file reports a missing or invalid helper as a load error, with the helper filename in the diagnostic. Unrelated files continue loading.
2. Evaluate the helper lazily inside the importing file's existing instruction budget, using the normal text-only sandbox compiler. Build a fresh restricted module environment for that importer with the existing rule action and readback API. Omit the registration interfaces and module importer from that environment. Cache the returned table per importing file for that load. Only file initialization can request it, with exactly one argument. This keeps writable exports and module locals separate across files and allows helper bodies to run under their caller's normal dispatch budget. No standard loader, package search, dynamic path, extra I/O API or nested instruction hook is needed.
3. Export a bounded point lookup such as `tools.get_point(kind, index)` for coordinate consumers and waypoint prechecks. Keep `tools.mark_exists(index)` for the two callers that already use `mark.exists`. Both use one numbered missing-point readback. The latter preserves the action's existing validation path for invalid indices. Use waypoint range 0–9999 and mark range 1–9999 for `get_point`. Each handler returns immediately on failure. Keep height decisions in scans and keep radio delivery on its existing path.
4. Document the import in the Lua rule guide. Keep `tools.lua` inside `config/rules/*.lua` so the offline rule checker and staged-file hook select it. Refresh the command-map rule hash with existing tooling. Check that the actual registration set is unchanged.

## Verification

- `load_rules` already builds per-file environments and runs each file under an instruction hook. An isolated sandbox probe confirmed that a Lua module called through a Python import callback returns its Lua table under the existing hook, propagates Lua runtime errors, and stops on the caller's budget.
- Add offline loader regressions for import ordering, independent module state, active-directory reload, exact module-name restriction, and isolated invalid/missing or over-budget helper failures. Exercise helper calls during a handler. Reuse the mark and waypoint rule tests. Cover existing mark existence refusal and preservation of the action validation path where existing rule tests omit them.
- Run body-layer checks, the Lua checker, staged Lua hook, and command-map check before independent review. The load contract warrants independent performance and security review. The design implements E1–E3 directly without a new player-facing behavior decision. Repeat alignment if a later implementation decision changes those expectations.

## Decisions requiring user input

None. Next action is implementation and verification.
