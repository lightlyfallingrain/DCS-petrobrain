---
name: luajit-math-max-nan-masks-missing-guard
description: Lua tests run under LuaJIT, whose math.max/min drop a NaN depending on argument order, so a missing finite guard before math.max can pass every test and still emit NaN in DCS's Lua 5.1
metadata:
  type: feedback
---

The aircraft-layer law tests pick the first of `luajit, lua5.5, lua5.1, lua` on PATH, which on
this Mac is **LuaJIT**. DCS embeds **Lua 5.1**. They disagree on NaN in `math.max`/`math.min`
(measured 2026-12-01):

| expression | luajit | lua5.5 | Lua 5.1 (source: `if d > dmax`) |
|---|---|---|---|
| `math.max(0/0, 0)` | `0` | `nan` | `nan` |
| `math.max(0, 0/0)` | `nan` | `0` | `0` |

So `return math.max(rise, 0.0)` with a NaN `rise` returns 0 under the test interpreter and NaN in
DCS. Found on BL-16's `law_terrain_rise_rate` (sortie 14 design pass): mutants that deleted the
NaN-ground and NaN-height guards still passed every test, because the NaN reached exactly that
`math.max` and LuaJIT dropped it.

**Why:** a negative-space test ("a NaN input gives 0") is green for the wrong reason here, and the
project's non-finite rule exists for the DCS runtime, not the test one.

**How to apply:** when a NaN guard sits upstream of a `math.max`/`math.min`, do not accept the test
as proof the guard works — run the mutant (delete the guard) and see whether it goes red. If it
does not, either add a case whose NaN reaches the output by another path (e.g. `inf`, which LuaJIT
does not drop: the `v = 1/0` case went red), or say in the report that the guard is untestable under
LuaJIT. Related: [[feedback_counterfactual_must_not_perturb_a_constant_the_test_imports]].

**"Untestable under LuaJIT" was not good enough** (review of the same pass, required fix 4). The
working shape, now in `test_flight_control_law_s14_2026_12_01.py`
(`test_a_non_finite_ground_or_height_gives_no_rise_under_puc_lua`): `monkeypatch.setattr(law,
"_EXEC_TOOLS", ("lua5.1", "lua5.5"))` and skip when `shutil.which` finds neither. `_run` reads the
module global at call time, so the patch takes; `flight_control.lua` loads under lua5.5. Prefer that
to reporting a blind spot. For the helper's own last line, `x > 0.0 and x or 0.0` is NaN-safe
under every interpreter (it only differs from `math.max` on `-0.0`). See
[[mutate-nan-guards-under-puc-lua]] (reviewer).
