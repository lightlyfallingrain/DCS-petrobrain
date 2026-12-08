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

### Re-check (2026-12-08, fix commit `bb8f21a4`)

**Required fix 1 is closed for the `text` vector.** The worst 3-character match count measured
(5,203, Kola "jar") leaves about a 6.3× margin under 32,766, the realistic floor on python.org Windows
and macOS Python (SQLite ≥3.32 has been bundled since Oct 2020, before the project's 3.11 floor).
WSL/Ubuntu allows 250,000 (Debian has patched this since 2013). `WM-B10` keeps the general
"no hard cap" risk, along with its own open item to check the real Windows Python.

**New finding: `kinds=` on `/find_place_by_name` is an independent, unvalidated vector.**
`api/server.py` `_find_place_by_name_response` does `kinds_param.split(",")` with no validation, and
every element binds one variable in `feature_name_ascii_matches`'s `kind IN (?,…)`. Reproduced:
`text="LAT"` with ~33,000 empty comma-separated tokens (~33 KB, fits one request line) against a
connection limited to 32,766 raises an uncaught `sqlite3.OperationalError`. This predates the fix.

**Verdict: NEEDS FIXES.** Required fix 2: bound and validate `kinds` (both the single-theatre and
multi-theatre handlers).

### Re-check (2026-12-08, fix commit `07632519`)

**Required fix 2 is closed.** `_parse_kinds` (`api/server.py`) strips the list, drops empty tokens
and de-dupes. An empty result counts as a missing param, and more than `_MAX_KIND_FILTERS = 12`
distinct kinds gets a `400` before any SQL variable is bound. Both handlers share
`_find_place_by_name_response`. Reproduced at `SQLITE_LIMIT_VARIABLE_NUMBER = 32766`: pre-fix
(`f1aa335c`) 33,000 kinds still raises; post-fix the same payload, the 33,000-comma payload and
13 kinds all return `400`. 12 real kinds returns `200`. No other path to an uncaught
`OperationalError` or 500 on this endpoint (repeated keys, `features_by_ids`, `fold_name` cost
re-checked).

### Verdict (batch `a5073874..07632519`): **PASS**

Both required fixes closed. `WM-B10` (real Windows SQLite limit) stays open; it predates this branch
and is out of scope.
