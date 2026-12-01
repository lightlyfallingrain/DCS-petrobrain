---
name: nan-and-inf-take-different-paths-in-the-law
description: BL-16 flight_control.lua — NaN reaches the output hold (U44 release) but ±inf can be clamped to a finite hard-over stick; a recovery-only non-finite test misses the inf case. Also: read_measured and read_estimator_raw share mocks, so isolate with a shadowing patch.
metadata:
  type: feedback
---

In BL-16's Lua law, a non-finite input does not have one failure mode. Measured 2026-12-01 (Q-b,
`read_estimator_raw` guards): with a guard reverted, NaN on any estimator read ends in the output
hold and U44's `output_hold` release; **±inf on the body roll rate is clamped somewhere before the
output and drives the roll stick to ±1.0 for the whole bad window, take still "active"**. A test
that only asserts "take survives and axis answers afterwards" (R2's recovery shape) stays green
for that mutation.

**Why:** "sane values, always" — the dangerous case is the finite-but-wrong one, which no hold
and no release can see. Found only because the mutation sweep ran NaN, +inf and -inf separately.

**How to apply:**
- Parametrize non-finite tests over NaN, +inf and -inf, and run the per-guard mutation for each.
- Add an assertion on axis excursion *during* the bad window, not only recovery after it.
- `read_measured` and `read_estimator_raw` call the same `LoGet*` mocks, and `read_measured`'s
  own guards (bank → envelope release "nan") fire first. To test an estimator guard alone, patch
  `local function read_estimator_raw(...)\n` to shadow the getters as locals (see
  `_EST_READ_PATCH` in `test_flight_control_law_review_2026_12_01.py`). `module._run`'s patches
  use `str.replace` (all occurrences) — read_measured and the estimator have byte-identical
  angular-rate lines, so a mutation needle needs surrounding context to be unique.

Related: [[nonfinite-guard-fail-open-and-do-not-cache]], [[nan-guard-must-cover-every-operand]].
