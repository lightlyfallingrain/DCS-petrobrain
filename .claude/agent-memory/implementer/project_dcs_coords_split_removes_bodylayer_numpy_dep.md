---
name: dcs-coords-split-removes-bodylayer-numpy-dep
description: Splitting dcs_to_wgs84_array out of the coordinate library's __init__ (plans/hq-chart-layers/plan.md Stage 1) made body-layer's declared numpy dependency dead weight -- measured, not assumed; flagged rather than removed since Stage 1 was scoped as no-behaviour-change
metadata:
  type: project
---

`plans/hq-chart-layers/plan.md` Stage 1 moved world-model's `src/coordinates/` to a standalone
`dcs-coords/` library and split the one numpy-dependent function (`dcs_to_wgs84_array`) into its
own `dcs_coords/arrays.py`, specifically so scalar-only consumers would not need numpy. That
measurably frees **body-layer** too, not just the chart-fit tool the plan was written for:
`body-layer/pyproject.toml`'s `numpy>=1.26,<2.5` dependency was added 2026-10-02 because the
*old*, unsplit `coordinates/__init__.py` imported numpy unconditionally — any import of that
module, even just for the scalar `dcs_to_wgs84`, pulled numpy in via `perception.association`.

Confirmed empirically (an isolated pyproj-only venv, no numpy installed, importing `dcs_coords`,
`query.describe`, `store.reader`, `query.line_of_sight` — body-layer's actual import graph into
world-model/dcs-coords): all four import clean, and `grep` over `body-layer/src` and
`body-layer/tests` finds zero direct numpy imports anywhere.

**Why:** body-layer's numpy dependency is now dead weight, kept declared rather than removed
because Stage 1 was explicitly scoped as "no behaviour change" and the plan's own Affected-Files
list for `body-layer/pyproject.toml` named only `mypy_path`/`pythonpath`/`known-first-party` —
removing a dependency is a separate decision even though it changes nothing at runtime.

**How to apply:** if a future task touches `body-layer/pyproject.toml`'s dependency list (a
cleanup pass, a dependency audit), removing `numpy` there is a safe, measured simplification —
re-verify with the same isolated-venv-import check before removing, in case something has started
depending on `dcs_coords.arrays` in the meantime.
