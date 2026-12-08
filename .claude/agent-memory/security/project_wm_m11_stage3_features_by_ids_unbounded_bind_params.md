---
name: wm-m11-stage3-features-by-ids-unbounded-bind-params
description: find_place_by_name's new features_by_ids() binds one SQL param per matched id with no cap -- a second, more easily triggered instance of the features_in_bbox/SQLITE_LIMIT_VARIABLE_NUMBER class, reachable with a single-character /find_place_by_name query
metadata:
  type: project
---

WM-M11 Stage 3 (`plans/wm-m11-stage3/plan.md`) rewrote `find_place_by_name` to prefilter in SQL
(`store/reader.py: feature_name_ascii_matches`, `instr()` over `idx_feature_kind_name_ascii`,
correctly parameterized, no injection) and fetch the match set via a **new** function,
`features_by_ids(conn, ids)` -- `"WHERE id IN (" + ",".join("?" for _ in ids) + ")"`, one bind
parameter per matched id, **no `LIMIT` anywhere in either function**.

This is the same class [[project_world_model_full_audit_2026_10_05]] already flagged for
`features_in_bbox` ("`SQLITE_LIMIT_VARIABLE_NUMBER` is 250,000 on the bundled SQLite here but
32,766 on stock >=3.32 ... a build-dependent cliff, not a theatre-independent safe one") and
`WM-B10` tracks for that call site — but `features_by_ids` is a **new** site this stage introduced,
and it is *easier* to hit: `features_in_bbox` needs a geographically dense bbox to build a large
candidate-id list, while `find_place_by_name`'s match count is controlled directly by `text` —
a single common letter (e.g. `text=a`) against the `settlement`/`named_place`/`airfield`/`navaid`
kinds (~49k named rows in the largest theatre per the plan's own count) plausibly returns thousands
of matches with zero geographic reasoning needed.

**Demonstrated directly** (not asserted): built an in-memory store with 2000 `settlement` features
all containing `"a"`, called `conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)` (the
historical/stock default — this project's own 2026-10-05 audit already measured real builds using
999), then `find_place_by_name(conn, "a", ["settlement"])` →
`sqlite3.OperationalError: too many SQL variables`, raised from inside `features_by_ids`.
`/find_place_by_name` (`world-model/src/api/server.py`, LAN-reachable, `HTTPServer` not threaded) has
no `try/except` around this call (contrast `_require_float`'s own `ValueError` → clean `400`
pattern) — the exception propagates to `socketserver`'s own per-request handler, which prints a
traceback and resets that one connection; the server itself survives (confirmed by reading
`socketserver.BaseServer._handle_request_noblock`'s `handle_error`/`shutdown_request` path, not by
spinning up a live server in this pass).

Reported as a **required fix** in `plans/wm-m11-stage3/security-review.md` (Mode 2, 2026-12-08):
add a `LIMIT` to `feature_name_ascii_matches`'s SQL (a name-lookup tool has no legitimate need for
thousands of results) and/or cap `features_by_ids`'s input length / chunk it under
`SQLITE_LIMIT_VARIABLE_NUMBER`. The same uncapped path is also reachable in-process via
`body-layer/src/belief/tools.py:find_place` (a potential LLM-tool-call angle if a hijacked model were
ever induced to query a single common letter) — not chased further here since the fix is the same
regardless of which caller reaches it.

**Checked and cleared in the same pass, for future reference — do not re-derive:**
- `instr()`-based SQL in both new reader functions is fully parameterized; only the placeholder
  *count* (never content) is f-string-built from `len(kinds)`/`len(ids)` — the same safe idiom
  `all_features`/`features_in_bbox` already use. No SQL injection.
- `text_fold.fold_name`'s NFKD-normalize-and-strip-combining-marks is linear in input length (no
  combining-mark/compatibility-decomposition blow-up like a decompression bomb) — a long `text`
  query string costs proportional CPU, nothing combinatorial. HTTP request-line length is also
  already capped (~64 KB) by stdlib `http.server`, pre-existing and untouched by this stage.
- `tools/benchmark_wm_m11_stage3.py` is a local CLI dev tool (argparse `Path`, not network-reachable)
  and already gates `--positions` with `math.isfinite()` per the Reviewer's own optional note on this
  branch — clean.
