---
name: hq-chart-layers-fit-gate-and-lib-seam
description: RC-4 HQ chart layers (2026-12-10) -- chart fit must be checked against DCS features not the printed grid; runtime viewer needs no coordinate lib; shared lib installs by relative path because editable installs break worktrees
metadata:
  type: project
---

RC-4 (`plans/hq-chart-layers/plan.md`) has three design points that are not obvious, and that
later chart and coordinate work should reuse rather than re-derive.

1. **A chart fit to the printed graticule and grid cannot prove it lands on DCS features.** The
   RasterCharts are scans of real-world charts. M1 measured DCS airbase points 1.0–1.3 km from
   published ARPs, in varying directions, and the cause was never pinned down. So the fit's
   acceptance is DCS features at DCS x/z (navaids from `beacons.lua`, ILS axes, road junctions,
   runway ends) against their printed px. The fit stage opens with a measurement gate: a
   coherent offset gets a feature-anchored per-sheet fit, an irregular one stops and goes to the
   user.
   **Why:** a grid-only check shares any DCS-vs-real-world offset, so it would report success
   while every waypoint sat off its feature (goal-aligner Finding 3).
   **How to apply:** any future chart <-> DCS registration (other terrains, RC-B5..B7, the 64m
   tier) gets the same gate. Do not reuse `world-model/src/raster/registration.py` (64m sheet aa,
   ~5.5 km z error).

2. **The runtime viewer needs no lat/lon.** The fit maps chart px <-> DCS x/z directly. Only the
   offline fit tool needs pyproj and `dcs_coords`. The viewer server keeps Pillow as its only
   dependency, and its Windows deployment is unchanged.

3. **The shared `dcs-coords` library installs by relative path** (`../dcs-coords/src` in
   `mypy_path`, pytest `pythonpath` and the run scripts' `PYTHONPATH`), like body-layer <->
   world-model, not by `pip install -e`.
   **Why:** an editable install in the main checkout's venv resolves to the main checkout's
   source, so a worktree would silently test `main`'s copy.
   **How to apply:** for any future shared code, also update `.claude/scripts/fast-tests.sh`'s
   hard-coded `PP`.

Related: [[project_pydcs_and_syria_projection]], [[project_m2_rastercharts_plan]].
