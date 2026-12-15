---
name: hq-chart-layers-stage1-dcs-coords-approved
description: HQ chart layers (RC-4) Stage 1 -- dcs-coords library split, world-model/body-layer migrated -- reviewed and approved; one deferred Stage 2 pointer-line item carried forward
metadata:
  type: project
---

`plans/hq-chart-layers/plan.md` Stage 1 (commits `480860fd..45c42539`) moved
`world-model/src/coordinates/` into a standalone `dcs-coords/` library (package `dcs_coords`),
split the numpy-dependent array helper out (`arrays.py`), added `mgrs_to_wgs84` and a forced-zone
UTM pair, and migrated every world-model/body-layer caller. **Reviewed and APPROVED, full read.**

Verified independently rather than trusting `implementation.md`'s log: "moved verbatim" checked
against the actual `git show` diffs (byte-identical apart from docstrings/error strings;
`projections.py` is a 100%-similarity pure rename); every check in the log (ruff/mypy/pytest for
all three subprojects, including both subprojects' `mypy tests` pre-existing-error counts and the
full non-slow body-layer suite's exact pass count) was rerun from scratch and matched exactly.
`subprojects.sh --code`/`--roadmaps` and `fast-tests.sh`'s `PP` branching were run directly, not
just read. Confirmed by grep that every `tools/*.py` with its own `sys.path.insert` that imports
`dcs_coords` actually has the matching insert line (positive check, not absence-of-error).

**One deferred, non-blocking item carried forward for whichever stage touches
`world-model/src/raster/registration.py` next (most likely Stage 2, the chart fit)**: the plan's
own Stage 1 Affected-Files list asked for "one docstring line pointing at the new fit file, so
nobody mistakes it for the 32m answer" on that module. Not done in Stage 1 -- defensibly, since
the fit file (`chartfit.py`/`syria-32m.json`) doesn't exist until Stage 2, so there is nothing yet
to point at. **Check whether Stage 2's implementation/review actually adds that pointer line once
the fit file exists** -- if it doesn't, this is a real, if cosmetic, plan-item miss by then.

See also `[[architect/project_hq_chart_layers_fit_gate_and_lib_seam]]`,
`[[plan-aligner/project_hq_chart_layers_cap_overflow_vs_e7]]`,
`[[implementer/project_dcs_coords_split_removes_bodylayer_numpy_dep]]`,
`[[implementer/feedback_fast_tests_sh_broken_shebang_wsl]]` for the other roles' memories on this
same feature.
