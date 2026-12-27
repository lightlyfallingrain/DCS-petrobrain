# WM-B20 — `--srtm-grid-spacing-m` is not validated

- [>] **WM-B20 — a non-positive `--srtm-grid-spacing-m` builds an empty elevation grid reported as
  built.** #status/deferred · low priority (user, 2026-12-21) · split out of [[WM-M11]] Stage 5 item 4

  `tools/build_world_model.py:86` takes any float. A negative value yields negative `n_rows`, zero
  inserted samples, and a `grid` row written with `srtm_skipped=False`.

  Fix: reject spacing ≤ 0 m at argument parsing (and in `build_region`). Build-time only; affects
  no existing store.
