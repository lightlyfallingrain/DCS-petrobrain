---
name: bl16-two-hand-profile-fixtures-mirror-new-fields
description: aircraft-layer's flight_control.lua has TWO separate hand-written profile-table mocks (test_flight_control_law.py's `_PROFILE`, test_flight_control_lua.py's `flight_profile.ACTIVE`) — a new profile field read unconditionally in law_init_at_take/law_update breaks BOTH files, not just the one you edited
type: feedback
---

When adding a new `flight_profile.lua` field that `law_*` functions in `flight_control.lua` read
**unconditionally** (not only inside an `is_break`/branch-specific path), two *separate*
hand-written profile mocks need the field added, in two different test files:

- `test_flight_control_law.py`'s `_PROFILE` Lua table (the toy-plant pure-function suite).
- `test_flight_control_lua.py`'s `flight_profile.ACTIVE` Lua table (the whole-module IIFE suite
  that exercises `run_flight_control`/`request_take` etc.).

Both predate `flight_profile.lua` growing new fields across many amendments, and neither tracks the
real file automatically. `law_init_at_take` calling a new helper (e.g. a feed-forward target
function) that reads `profile.k_new_thing` with no nil-guard will crash with
`attempt to perform arithmetic on local 'x' (a nil value)` in **both** files' suites the moment any
scenario calls `law_init_at_take`/`law_update` — which is every scenario in both files.

**Why this was costly (BL-16 "Fly it like the pilot," 2026-11-30):** fixed `test_flight_control_
law.py`'s `_PROFILE`, ran that file's suite clean (226 passed), reported checks as green, then ran
the WHOLE subproject suite (`pytest tests -q`, which DoD runs anyway) and found 43 failures in
`test_flight_control_lua.py` from the exact same missing-fields cause. Caught before reporting
done, but only because the full-suite run was not skipped.

**How to apply:** when a `flight_profile.lua` field becomes a field every `law_update`/`law_init_
at_take` call reads (not gated behind a scenario-specific branch), `grep -rl "flight_control\|
flight_profile" aircraft-layer/tests/*.py` first, and check every hand-written profile-table mock
that result turns up — not just the file you're adding a test to. Pick values that make the new
field **inert** for every pre-existing scenario (0 gain, a degenerate band, the SAME value as an
existing coefficient at the regime those scenarios already run in) so no unrelated assertion
changes. Then run the FULL subproject suite, not only the file you touched, before calling checks
green — `aircraft-layer/CLAUDE.md`'s own Commands section runs `pytest aircraft-layer/tests -q`,
not a single file, for exactly this reason.
