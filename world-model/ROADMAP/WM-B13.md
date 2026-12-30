# WM-B13 — Two documented premises are stale by an order of magnitude — OBSOLETE

**Closed as obsolete 2026-12-30 (user):** the full-theatre build is deprecated (WM-M16), so no plan sizes against its timings; the "25–30 min" OSM figure survives only in historical plans, not in `world-model/CLAUDE.md`.

- [x] **WM-B13 — Two documented premises are stale by an order of magnitude; documentation
  correction only.** #status/done 2026-10-05 performance pass. (a) `world-model/CLAUDE.md` and
  `plans/osm-classified-cache/plan.md` justify the OSM cache by a *"~25-30+ minute"* parse; post
  `osmium tags-filter` it measures **85.9 s**, so the cache protects a 1.5-minute stage while 90 % of
  the build is elsewhere. **No recommendation to remove the cache** — just stop citing a figure that
  would mis-size the next decision. (b) [[WM-M7]]'s 449.3 s full-build baseline is quoted project-wide
  and is ~6× off the real ~82 minutes (see [[WM-M11]] Stage 4); the `[x]` WM-M7 entry keeps its historical
  number, but anything *planning* against it should cite the Afghanistan build note instead.
