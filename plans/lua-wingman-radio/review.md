# Lua wingman radio commands

Reviewer checked `6d25af0233a6c0870d031224762162edf166d6fa`. **NEEDS REVISION**.

## Required findings

- **Radio capabilities leak across concurrent dispatches.** `WingmanRadio.command` binds live callbacks onto the shared `WingmanScope` before `run_rule` and clears them afterward. The crew REPL and poll thread share this context, and ordinary rules can access the new action namespace. Pausing the poll thread after binding and running an `always` rule on the other thread gave that rule `queued = true`. After resuming a radio handler with an empty body, the exchange sent “Two.” and retuned Two. Formation uses the same shared scope. Keep these capabilities local to the current dispatch and cover the interleaving so the ordinary rule cannot change radio state or request immediate formation.
- **An oversized integer bypasses the intended slot guard.** `RadioClient` accepts arbitrary Python integers as wire slot values. The new Lua guard runs after conversion to a Lua table. Passing `channel = 10**24` to the shipped handler produced an `OverflowError` and set the action-file error flag. The old lookup declined it silently. Reject integer slot values that cannot safely cross the Lua boundary before invoking the Lua rule. Keep malformed channel requests silent without restoring a stock-rule ID bypass.

## Verification

- Independently ran 225 tests across the rules engine, flight actions, wingman dispatch, formation, retuning and reply scheduling. Lua syntax, command map, decision ledger and whitespace checks passed.
- U1 and E1 are implemented in the shipped Lua handlers and exercised with edited and differently named custom rules. The successful-send callback preserves the old-frequency acknowledgement sequence. E3 and E4 retain whole-flight reception, one immediate native request, failure readback and the existing queued setter. The scope and malformed-input findings prevent approval of E2.

Next action is implementation and independent re-review. Checks were offline.
