# Review — WM-M11 Stage 3 (DCS World video game add-on)

Reviewed `b86acd84` from an isolated snapshot (2026-12-07). Written to the branch by the main
loop from the reviewer's report.

**Verdict: APPROVED WITH MINOR FIXES.**

Checks: ruff format/check pass; mypy strict pass (74 files); pytest 623 passed, 3 skipped;
body-layer `tests/test_tools.py` 79 passed. `EXPLAIN QUERY PLAN` confirms
`SEARCH feature USING COVERING INDEX idx_feature_kind_name_ascii`: no row decode on a non-match.

## Required fixes

1. **Resident-cache tests cannot tell "cache engaged" from "cache inert, fallback correct".**
   Mutating the gate in `store/reader.py` (`_resident_features`, `> _RESIDENT_CACHE_MAX_FEATURES`
   → `> -1`) leaves all three `-k resident` tests green. Add a test that proves activation (call
   `_resident_features` directly: non-`None` under the threshold, `None` over it; or count
   `all_features` calls across repeated lookups).
2. **U2 scope — already settled.** The reviewer asked whether "orphan them" covered live-mission
   probe stores. The question put to the user named exactly those ("live-mission elevation/surface
   data, not rebuildable"), so the answer covers them. No action.

## Optional

- **Item 2 is worth much less than planned.** The 12-ridge/12-valley premise is stale (~235k each
  since WM-M10's geomorphons, so the gate excludes them). Only airfield (35) and runway (27) go
  resident. Main-loop measurement on syria-v4: airfield 1.76 → 0.02 ms, runway 1.90 → 0.05 ms per
  call, i.e. ~3.6 ms of a ~50 ms `describe_position`. `road` (~40 ms) is the real target. The
  roadmap's 101× text needs correcting before close.
- `tools/benchmark_wm_m11_stage3.py` `_parse_positions`: no `math.isfinite()` guard (dev-only CLI).
- `_resident_cache` is unbounded; fine under the one-connection-per-store server, worth a docstring
  note.
