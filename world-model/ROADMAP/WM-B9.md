# WM-B9 — `find_place_by_name` scans ~49k rows

- [x] **WM-B9 — `find_place_by_name` scans ~49k rows with four `json.loads` each: 507 ms vs 26.9 ms
  with a SQL-side `name LIKE` prefilter.** #status/done 2026-10-05 performance pass. This is crew-command latency
  the pilot actually hears, not a build-time cost. `all_features`-scans to substring-match a name.

  **CLOSED 2026-12-08** by `[[WM-M11]]` Stage 3 item 3 (`feature/wm-m11-stage3`): a SQL-side
  prefilter (`feature_name_ascii_matches`, `instr()` over a covering index, not `LIKE`) replaces
  the full-table decode. Measured on `syria-full.sqlite`
  (`research/2026-12-07-wm-m11-stage3-benchmark.md`): realistic needles ("dam", "Homs", "latakia")
  went from ~1.2 s to 2–5 ms, ~600×. A short/common needle (e.g. a single letter) can still match
  thousands of rows and decode them all — tracked separately as a MONITOR item in
  `plans/wm-m11-stage3/performance.md`, not required, and partly mitigated by the 3-character query
  minimum the same branch's security pass added.
