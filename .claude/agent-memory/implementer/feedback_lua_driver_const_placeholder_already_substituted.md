---
name: lua-driver-const-placeholder-already-substituted
description: module-level Lua driver string constants in aircraft-layer's toy-plant tests (e.g. _SORTIE_TWO_REPLAY_DRIVER) often end with .replace("{profile_path}", ...) baked in at definition time -- a later .replace() against the literal placeholder text silently matches nothing
type: feedback
---

Several module-level driver constants in `aircraft-layer/tests/test_flight_control_law.py`
(`_SORTIE_TWO_REPLAY_DRIVER`, `_TORQUE_COUPLED_PEDAL_CAP_DRIVER`, others) are defined as:

```python
_SOME_DRIVER = """
local PROFILE = dofile("{profile_path}").PROFILES["Mi-24P"]
...
""".replace("{profile_path}", str(_FLIGHT_PROFILE_LUA))
```

The `.replace(...)` runs **once, at module load**, so by the time any test reuses the constant, the
literal text `"{profile_path}"` no longer exists in the string — it already holds the real absolute
path. If you later write `_SOME_DRIVER.replace('local PROFILE = dofile("{profile_path}")...', ...)`
to inject a profile override (e.g. `PROFILE.some_field = 1.0`), `str.replace` finds no match and
returns the string **unchanged**, silently — no error, and the test runs against the un-overridden
real profile. Two before/after scenarios built this way can come back numerically identical and
look like a tautology-free pass when they are actually both running the unmodified default.

**How to apply:** when reusing an existing driver constant and injecting a profile override by
string match, match against the ALREADY-SUBSTITUTED text — build the search string with
`f'local PROFILE = dofile("{_FLIGHT_PROFILE_LUA}").PROFILES["Mi-24P"]'` (the real path, not the
placeholder), not the placeholder literal. Add an assertion that the match actually happened
(`assert search_string in built_driver`) so a future rename of the baked-in line fails loudly
instead of silently testing the wrong thing — caught exactly this way during BL-16 "Fly it like the
pilot" (2026-11-30): a before/after sideslip comparison via `_SORTIE_TWO_REPLAY_DRIVER` read
identical values for both rows until the match was fixed.
