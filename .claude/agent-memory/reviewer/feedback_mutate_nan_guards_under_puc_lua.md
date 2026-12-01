---
name: mutate-nan-guards-under-puc-lua
description: aircraft-layer Lua tests run LuaJIT, which hides NaN in math.max; to show a NaN guard is load-bearing for DCS's Lua 5.1, re-run the case with law._EXEC_TOOLS = ("lua5.5",) -- lua5.5 is on the Mac and shares 5.1's math.max NaN rule
metadata:
  type: feedback
---

To verify a NaN guard in the aircraft-layer law, run the mutant under a PUC Lua interpreter, not
only the suite's own interpreter.

- **Why the suite cannot do it:** the suite picks `luajit` first (`_EXEC_TOOLS`). LuaJIT returns 0
  for `math.max(0/0, 0)`, while Lua 5.1 and 5.5 both return NaN (5.1's loop is
  `if d > dmax`). So a guard upstream of a `math.max` can be deleted with every test staying green.
- **How:** `lua5.5` is installed on this Mac; `lua5.1` is not, though `luac5.1` is. Its `math.max`
  NaN behaviour matches 5.1. In a scratch script:
  - import `test_flight_control_law as law`;
  - set `law._EXEC_TOOLS = ("lua5.5",)`;
  - optionally point `law._FLIGHT_CONTROL_LUA` at a mutated copy;
  - call the pure function through `law._run`.
- `flight_control.lua` loads under 5.5 for pure helpers.

**Why:** on the sortie 14 design pass (2026-12-01), the implementer found the blind spot and wrote
it to memory ([[luajit-math-max-nan-masks-missing-guard]], implementer). The guards were still
defended by nothing. I deleted the NaN-ground and NaN-height guards in `law_terrain_rise_rate`:
- under LuaJIT, all six non-finite tests stayed green;
- under lua5.5, two of them returned `nan`.

That turned "the implementer says it is untestable" into a required fix with a concrete test shape.

**How to apply:** whenever a review asks "are the guards right for 5.1", do not answer by reading
the code. Mutate the guard out and run the case under lua5.5. If the suite cannot see the
difference, ask for the PUC-interpreter run in the test itself, skipped when no PUC Lua is on PATH.
Related: [[feedback_every_guard_entry_needs_a_failing_counterfactual]].
