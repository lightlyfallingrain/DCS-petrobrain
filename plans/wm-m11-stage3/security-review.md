## Security Deep Analysis: wm-m11-stage3 (DCS World video game add-on)

Mode 2, 2026-12-08, range `a5073874..d68d93b4`. Written to the branch by the main loop from the
security agent's report.

### Dependency Status
No dependency change: `world-model/src/text_fold.py` uses only stdlib `unicodedata`.

### Code Findings
| File | Pattern | Assessment | Action |
|---|---|---|---|
| `store/reader.py` `feature_name_ascii_matches()` / `features_by_ids()` | One bind parameter per matched id, no cap | **Reproduced:** 2,000 matching rows, `SQLITE_LIMIT_VARIABLE_NUMBER` set to 999 → `find_place_by_name(conn, "a", ["settlement"])` raises `sqlite3.OperationalError: too many SQL variables`. `/find_place_by_name` in `api/server.py` does not catch it: that request dies with a traceback, the server keeps running. A one-letter query is enough to trigger it. New site; same class as `WM-B10` (`features_in_bbox`). | **Required** |
| same, `instr(name_ascii, ?)`, `kind IN (?,…)` | f-string placeholder count | Fully parameterized; only the count is formatted. Same idiom as `all_features`. No injection. | None |
| `text_fold.fold_name()` | NFKD over caller text | Linear in input length; request line already capped (~64 KB) by `http.server`. | None |
| `tools/benchmark_wm_m11_stage3.py` | Local CLI | Not network-reachable; `isfinite` guard present. | None |
| `store/schema.py`, `writer.py` | Build-time `name_ascii` | Derived from existing offline ingestion; no new trust boundary. | None |

### Verdict
**NEEDS FIXES**

### Required Fixes
1. A large match set must not raise. Bound `features_by_ids`'s bind-parameter count (chunk the id
   list) and/or cap the match set, so a short `/find_place_by_name` query cannot raise an uncaught
   `sqlite3.OperationalError`.
