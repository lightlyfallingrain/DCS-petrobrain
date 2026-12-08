# WM-M11 Stage 3 — before/after on syria-full.sqlite (2026-12-07)

Petrobrain is a DCS World video game add-on. Measured by the main loop, WSL machine, with
`tools/benchmark_wm_m11_stage3.py`.

**Method.** *Before*: `main` at `a5073874` (`git archive` snapshot, benchmark tool copied in), against
`~/dcs-petrobrain-world-models/syria-full.sqlite` (schema v3, built 2026-10-12), 5 iterations.
*After*: `feature/wm-m11-stage3` against a **copy** of that store migrated in place to v4 —
`ALTER TABLE feature ADD name_ascii`, filled with `text_fold.fold_name` (31,648 named rows, 2.0 s),
both new indexes created, `schema_version` set to 4, no `sqlite_stat1` (as a fresh build would
have none), 20 iterations. A real rebuild will lay out pages differently; the shape of the
result will not change.

## `find_place_by_name` — mean ms (matches)

| needle | before | after |
|---|---|---|
| dam | 1332.8 (222) | 5.2 (222) |
| airport | 1257.4 (6) | 2.1 (6) |
| gumusler | 1183.0 (0) | 1.9 (2) |
| Homs | 1206.2 (6) | 2.1 (6) |
| latakia | 1210.5 (13) | 2.0 (13) |
| incirlik | 1194.6 (2) | 1.9 (5) |
| abu al duhur | 1162.8 (0) | 1.8 (0) |

~600×. Match counts unchanged except where accent folding (U1) now finds more: `gumusler` →
"Gümüşler …", `incirlik` → the "İncirlik" spellings.

## `describe_position` — mean ms

| position | before | after |
|---|---|---|
| centre (-38240, 35167) | 61.5 | 48.2 |
| (-245076, -157637) | 27.2 | 26.4 |
| (168596, 227971) | 56.9 | 54.8 |

**Item 2's premise is stale.** The 2026-10-05 measurement (29.8 ms of 40.8 ms in rare kinds) was
taken when `ridge`/`valley` held 12 features each. Since WM-M10's geomorphons they hold ~235k on
Syria, so the resident cache's 2,000-row gate (correctly) excludes them, and with
`idx_feature_kind` they cost ~0.2 ms per call anyway. Only `airfield`/`runway` go resident.

**The dominant cost now is `road`**: 2 `features_in_bbox(["road"])` calls per `describe_position`
at ~20 ms each (`json.loads` of large unclipped `.routes` polylines + `distance_point_segment`
over every vertex), ~40 ms of ~50 ms at the centre position. Not in Stage 3's scope.
