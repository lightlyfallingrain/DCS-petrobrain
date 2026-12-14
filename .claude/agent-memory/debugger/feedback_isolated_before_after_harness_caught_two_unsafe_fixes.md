---
name: isolated-before-after-harness-caught-two-unsafe-fixes
description: building a clean A/B harness (same cached survey/clicks, swap only the module under test) against real data caught two shipped-looking fixes before commit, when ruff/mypy/pytest all passed on both
type: feedback
---

**Lesson (self-derived, not a user correction): when debugging a data-fitting/geometry bug, build
an isolated before/after comparison against real (or realistic) data before trusting that a fix is
safe, even when the standard checks pass.** On the RC-4 chart-fit corner bug, two successive fix
attempts passed `ruff format/check`, `mypy --strict`, and the full existing `pytest` suite with zero
failures -- and both were real regressions (107 good cells -> 57, then -> 41) only visible by
re-running the actual pipeline (`chartlines.build_results`/`fit_cells`) against the same cached
survey and clicks with only the one module swapped between git `HEAD` and the working tree, and
diffing verdict counts.

**Why this matters beyond this one bug**: the existing test suite could not catch either
regression because the regressions were in *emergent* behaviour across many cells interacting
through shared geometry (a corner shared by 4 cells), not in any single function's own unit
contract -- every function still did exactly what its own docstring/signature promised. Unit tests
on synthetic single-cell/single-edge data are necessary but not sufficient for this class of bug;
they should be written (and were, after the fix was confirmed safe this way) as regression tests,
but the *proof of safety* came from the real-data A/B, not from them.

**How to apply**: when a fix touches a shared/aggregate computation (a corner used by 4 cells, a
global ranking, a pooled statistic), before shipping, run the actual before/after on the largest
realistic dataset available and diff a cheap, honest summary statistic (here: `Counter(verdict)`),
not just "does it still pass the tests." If the summary gets worse in aggregate, stop and
re-diagnose before writing a single additional line of "fix" code on top.
