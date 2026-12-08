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

## Re-review after `d68d93b4` (U3 cache removal), 2026-12-08

**Verdict: APPROVED.** No required or optional fixes. Repo-wide grep finds no remaining
resident-cache references; items 1 and 3 untouched by the fix commit; `isfinite` guard applied.
Required fix 1 above is moot (the mechanism is gone). Checks on a `d68d93b4` snapshot: ruff clean on
touched files (pre-existing failures in `tools/validate_m7_stage3.py`, `tools/spike_junction_walk.py`
date from before the branch); mypy 74 files clean; world-model 620 passed, 3 skipped; body-layer
`test_tools.py` + `test_enrichment.py` 157 passed against this snapshot's world-model.

## Review of `bb8f21a4` (3-character minimum, security fix), 2026-12-08

**Verdict: APPROVED.** No required fixes. Trim → fold → `len < 3` matches the user's direction;
mutation (`_MIN_QUERY_LEN = 1`) turns the 1-char, 2-char and padded-to-2 tests red. No
mission/trigger-zone references. Checks on a `bb8f21a4` snapshot: world-model 626 passed, 3 skipped,
ruff/mypy clean; body-layer ruff/mypy clean (102 files), `test_tools.py` + `test_tool_api.py` 84 passed.

Optional: the bind-limit margin was measured on the dev machines, not the Windows DCS box where
body-layer runs world-model in-process. Python 3.11+ makes a pre-3.32 SQLite implausible, so this is
a reasoned closure, not a measured one.

## Review of `07632519` (kinds= validation, security fix 2), 2026-12-08

**Verdict: APPROVED.** Both handlers go through `_find_place_by_name_response` → `_parse_kinds`.
An empty-token flood behaves like a missing param; more than 12 distinct kinds gets a 400. The 12 was
checked against every kind the writers can produce. Mutation: reverting `_parse_kinds` turns the
flood and >12 tests red. Checks: ruff and mypy clean; world-model 630 passed, 3 skipped.

Optional: `test_find_place_by_name_kinds_whitespace_and_duplicates_cleaned` passes even with
cleaning reverted, because its last token already equals `named_place`. Give every token
whitespace to make it bite.
