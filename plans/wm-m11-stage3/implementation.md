### Implementation Summary

Implemented `plans/wm-m11-stage3/plan.md` in full: four stages, one commit each, on
`worktree-agent-a1d834458d51d50ab` (branched from `feature/wm-m11-stage3` @
`28271179982dbdb9844c3c9ac27b074c3cf2d033`, fast-forward-merged into this worktree
before any edits). Petrobrain is a DCS World video-game add-on; nothing here touches
real hardware.

- Stage 1 (`feature.name_ascii` + `idx_feature_kind` + `text_fold.fold_name`,
  `SCHEMA_VERSION` 3 -> 4): `9258fb20`
- Stage 2 (`find_place_by_name` SQL prefilter + folding): `ab87fb5e`
- Stage 3 (resident cache for `ridge`/`valley`/`airfield`/`runway`): `ce18ee4e`
- Stage 4 (before/after benchmark tool): `04b6c8c7`

### Files Changed

- `world-model/src/store/schema.py` — `feature.name_ascii TEXT` column,
  `idx_feature_kind`/`idx_feature_kind_name_ascii` indexes, `SCHEMA_VERSION` 3 -> 4,
  version-history docstring entry.
- `world-model/src/text_fold.py` (new) — `fold_name()`: `casefold()` → 5-entry explicit
  map (`ø`/`ı`/`æ`/`ł`/`đ`) → NFKD-normalize → strip combining marks. Verified directly
  against every example in the plan (Gümüşler, Kınık, Øvre, Vejärvi, straße, İ, Łódź,
  Đorđe) before writing the tests, not asserted from the plan's prose.
- `world-model/src/store/writer.py` — `insert_features` computes `name_ascii =
  fold_name(feature.name)` and writes it; no `StoredFeature` dataclass change.
- `world-model/src/store/reader.py` — `feature_name_ascii_matches()` (SQL prefilter,
  returns `(id, name_ascii)` pairs so confidence reads straight from the SQL result,
  no second Python-side fold); `features_by_ids()` (factored out of `features_in_bbox`'s
  fetch-by-id shape, not wired back into it); the resident-cache machinery
  (`_resident_cache`, `_resident_cache_key`, `_resident_features`,
  `_nearest_in_feature_set`) and `nearest_feature`'s new `use_resident_cache` parameter.
- `world-model/src/query/search.py` — `find_place_by_name` rewritten to use the new
  reader functions + `fold_name`; `_match_confidence` deleted.
- `world-model/src/query/describe.py` — the four `ridge`/`valley`/`airfield`/`runway`
  `nearest_feature` calls pass `use_resident_cache=True`.
- `world-model/pyproject.toml` — `text_fold` added to ruff's `known-first-party` list
  (same invocation-cwd-independence reason as the existing entries).
- `world-model/tools/benchmark_wm_m11_stage3.py` (new) — before/after timing tool for
  `find_place_by_name`/`describe_position` against a real store; prints one JSON report.
- `world-model/tests/test_text_fold.py` (new), `test_store_roundtrip.py`,
  `test_query_search.py`, `test_store_reader.py` — see Tests Added.
- `world-model/tests/test_describe_position.py` — three fixtures' hardcoded
  `open_probe_store(..., 3)` changed to the imported `SCHEMA_VERSION` constant (not in
  the plan's test-impact list — found by running the full suite; see Notable
  Discoveries).
- `.claude/agent-memory/implementer/project_schema_version_bump_breaks_hardcoded_probe_fixtures.md`,
  `feedback_file_path_cache_key_must_tolerate_deleted_file.md` (new memory files).

### Tests Added

- `test_text_fold.py` — 11 tests: precomposed-diacritic stripping, U1's own
  "Gumusler"-in-"Gümüşler Göleti" substring check, eszett/dotted-İ (casefold-only, no
  map needed), the five explicit-map letters, uppercase-via-casefold-pairing, case
  insensitivity, and two documented-limitation negatives (Cyrillic, Arabic not
  transliterated).
- `test_store_roundtrip.py` — index-presence (`idx_feature_kind`,
  `idx_feature_kind_name_ascii` via `PRAGMA index_list`), and
  `name_ascii` computed-from-`name`/`NULL`-for-unnamed roundtrip.
- `test_query_search.py` — 10 new tests on a dedicated `_diacritic_fixture_conn`:
  ASCII-query-matches-diacritic-name, a second diacritic example, the explicit-map
  letter (Kınık), eszett, exact-vs-substring confidence under folding, Cyrillic
  negative-and-own-script-positive, and a literal `%`/`_`/`\` name+query round-trip
  (proves `instr()` needs no escaping).
- `test_store_reader.py` — 3 new tests: resident-cache-agrees-with-SQL-path (random
  points, same spirit as the existing R*Tree-vs-brute-force test), a *real*
  threshold-crossing (`_RESIDENT_CACHE_MAX_FEATURES + 1` features inserted, not
  mocked), and rebuild-at-same-path-invalidates-cache (confirmed non-flaky: `mtime_ns`
  reliably differs between the two real `open_for_build` calls, measured directly
  rather than assumed).

### Checks

(world-model/ — the only subproject touched; body-layer's `find_place_by_name` caller
is an in-process import but is fully monkeypatched in its own tests, so body-layer's
suite could only confirm call-signature compatibility, not exercise the new code —
done anyway, see below)

- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `cd world-model && .venv/bin/mypy src` (run via the main checkout's venv, see Notable
  Discoveries): pass, 74 source files, no issues
- `pytest tests/ -q`: pass, 623 passed, 3 skipped
- `tools/benchmark_wm_m11_stage3.py` — ruff format/check and
  `mypy --explicit-package-bases` clean individually (not part of the Commands-scoped
  `src tests` check, same as every other `tools/*.py` script); smoke-tested against a
  built fixture store (not `syria-full.sqlite` — doesn't exist on this machine), see
  below.
- body-layer: `pytest tests/test_tools.py -q` — 79 passed (confirms `find_place_by_name`
  call-signature/import compatibility; does not exercise the real SQL/folding path,
  since every `test_tools.py` fixture monkeypatches the function itself).

### Notable Discoveries

- **No `.venv` exists in this worktree** (`world-model/.venv/bin/python` → No such
  file). Resolved by invoking the main checkout's `/home/sg/Code/DCS-petrobrain/
  world-model/.venv/bin/python3` directly (not through the broken-shebang `python`
  symlink) from inside this worktree's `world-model/` directory — the venv's packages
  are not path-bound to the checkout it was created in. `pytest-xdist` is not installed
  there either (matches the task brief's warning).
- **The SCHEMA_VERSION bump broke an existing test the plan's test-impact list did not
  name.** Three `test_describe_position.py` fixtures hardcoded `open_probe_store(path,
  theatre, 3)` — `3` meaning "the current SCHEMA_VERSION" when written. After the bump
  to 4, `probe_store.schema.check_probe_paired_with_base` (which compares the probe
  store's recorded `base_schema_version` against the *live* base store's real
  `SCHEMA_VERSION`) silently mismatched, and `describe_position` fell back to
  base-only — the test still ran and still passed its `assert`s' *shape*, caught only
  because the asserted *value* (`elevation.source == "dcs_probe"` instead of
  `"probe"`, `elevation.dcs_m == 123.4` instead of `999.0`) was now wrong. Fixed by
  importing `store.schema.SCHEMA_VERSION` and passing that symbol instead of the
  literal in the three "should pair cleanly" fixtures; the one fixture that
  deliberately tests a mismatch (`base_schema_version=999`) was left untouched, since
  999 is still not the live version either way. Saved as agent memory (see Files
  Changed) — this is the second time this exact SCHEMA_VERSION/probe-store interaction
  has surfaced (the first, architect memory `project_base_schema_bump_orphans_probe_
  store.md`, is about a real on-disk probe store rather than a test fixture).
- **Architectural risk worth flagging to the Reviewer/user, not fixed here**: this
  plan's SCHEMA_VERSION bump (user-approved, "no big deal... rebuild when it's
  needed") also orphans any *real* on-disk `<region>-probe.sqlite` the user has already
  built from a live DCS mission — `check_probe_paired_with_base` will refuse it against
  the rebuilt base store, and `describe_position` will silently fall back to base-only
  elevation/surface_type (never crash, per that function's own contract) until a new
  probe store is built against the new base. Probe data "comes from live DCS missions
  and cannot be rebuilt" (same architect memory). The plan does not mention this
  specific consequence; the user's "rebuild is fine" direction was about the *base*
  store, and it is not clear whether they knew it also invalidates any accumulated
  probe data. Worth a one-line confirmation before/after this merges.
- **`store/reader.py`'s new resident cache broke a different existing test** (not
  named in the plan either): `test_api_multi_theatre.py::
  test_connection_is_cached_not_reopened_per_request` deletes a store's on-disk file
  after opening a connection to it, to prove the cached connection still answers. The
  cache key's `Path(db_path).stat()` call raised `FileNotFoundError` in that scenario.
  Fixed by catching `OSError` and treating it as "no cache available" (same as an
  in-memory connection) — saved as agent memory.
- **`tools/benchmark_wm_m11_stage3.py` could not be run against `syria-full.sqlite`**
  (does not exist on this machine, per the task brief and the plan's own Risks &
  Unknowns). Ran instead against a small fixture store built via `store.writer`
  directly (one `named_place` with a diacritic name, one `airfield`) — confirmed the
  tool runs end-to-end, correctly resolves the theatre from the built region, and that
  the diacritic needle "gumusler" matched "Gümüşler Göleti" through the tool's own
  call path (not just the unit tests). **This is not a measurement of the plan's
  101x/prefilter performance claims** — that requires the user to run this tool on the
  machine with `syria-full.sqlite`, once on `main` and once on this feature branch, and
  record the comparison in a dated `research/` note, per the plan's own Stage 4
  instructions. Not done here; cannot be done here.
- **`tools/` is outside the Commands-scoped `ruff format/check src tests`** — confirmed
  by running the canonical command, which does not touch `tools/` at all, and several
  *pre-existing* `tools/*.py` scripts fail `ruff format --check`/`ruff check` today
  (unrelated to this change). The new benchmark tool was checked individually
  (`ruff format/check tools/benchmark_wm_m11_stage3.py`, `mypy tools/
  benchmark_wm_m11_stage3.py --explicit-package-bases`) and is clean on its own.
- **No deviation from the plan's design** — U1's accent-insensitive-by-construction
  requirement, the `instr()`-not-`LIKE` choice, the `(id, name_ascii)` SQL-result
  confidence computation, the resident-cache key shape, and the four `use_resident_
  cache=True` call sites all match the plan as written.

### U3 — resident cache (item 2) removed, 2026-12-08

Per `plans/wm-m11-stage3/plan.md`'s "U3 — drop item 2, the resident cache": the
`research/2026-12-07-wm-m11-stage3-benchmark.md` measurement found `ridge`/`valley`
now hold ~235k rows each (WM-M10 growth), above the 2,000-row gate, so the 101×/0.296
ms figure this stage shipped on no longer held — only `airfield`/`runway` would ever
go resident, for ~3.6 ms of ~50 ms. User decided to drop it.

- `world-model/src/store/reader.py` — removed `use_resident_cache` from
  `nearest_feature`'s signature and docstring, `_resident_cache`/`_resident_cache_key`/
  `_resident_cache_db_path`/`_resident_features`/`_nearest_in_feature_set`, and
  `_RESIDENT_CACHE_MAX_FEATURES` with its module-level comment. The now-unused
  `pathlib.Path` import went with it.
- `world-model/src/query/describe.py` — the four `use_resident_cache=True` call sites
  (`ridge`, `valley`, `airfield`, `runway`) dropped the argument; `nearest_feature` now
  always takes the plain expanding-radius path for them.
- `world-model/tests/test_store_reader.py` — removed the three resident-cache tests
  (`..._agrees_with_sql_path`, `..._gate_falls_back_above_threshold`,
  `..._invalidates_on_rebuilt_file`) and the now-unused `_RESIDENT_CACHE_MAX_FEATURES`
  import. No tests in `test_describe_position.py` or `test_api_multi_theatre.py` were
  cache-specific — confirmed by grep before editing — so nothing there needed removal.
  `test_api_multi_theatre.py::test_connection_is_cached_not_reopened_per_request`
  (the API server's own connection cache, unrelated to the dropped feature cache) is
  untouched, as the task specified.
- `world-model/tools/benchmark_wm_m11_stage3.py` — module docstring no longer claims to
  measure "101x / 0.296 ms for the resident cache" (stale now that item 2 is gone);
  reworded to name only the remaining `find_place_by_name` prefilter and point at this
  U3 entry. Also added a `math.isfinite()` guard in `_parse_positions` on the reviewer's
  suggestion — a non-finite `--positions` value now raises `ValueError` instead of
  silently reaching `describe_position`.
- `world-model/ROADMAP/WM-M11.md` — Stage 3 item 2's original text is kept verbatim;
  appended a "DROPPED 2026-12-08 (U3)" note citing the benchmark note and `[[WM-B17]]`
  (the road-lookup cost the same benchmark surfaced).
- `plans/wm-m11-stage3/plan.md` already carried the U3 decision (written 2026-12-08,
  before this implementation pass) — no change needed here.

Items 1 (`idx_feature_kind`, `SCHEMA_VERSION` 4) and 3 (`name_ascii`/`text_fold`/
`find_place_by_name` prefilter) are untouched by this pass.
