# WM-B14 — A region-row-less store slips past body-layer's startup guard — OBSOLETE

**Closed as obsolete 2026-12-30 (user):** only an interrupted full-theatre build, deprecated by WM-M16, can leave a store without its region row; gathered stores are created in a temporary file with the region row and renamed (`store/writer.py` `create_store_if_missing`).

- [x] **WM-B14 — A schema-valid but region-row-less store slips past body-layer's startup guard.** #status/done
  2026-10-05 security audit, after correcting a subagent's overstatement: the guard **does** catch an
  empty or foreign sqlite file (no `region` table → `sqlite3.Error` → `parser.error`). Only the
  narrow case passes — reachable from a full-theatre build interrupted between `create_schema` and
  `insert_region`, which [[WM-M11]] Stage 5's `--srtm-grid-spacing-m` item can also produce. One row
  count at open.
