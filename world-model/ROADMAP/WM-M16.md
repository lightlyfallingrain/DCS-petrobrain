# WM-M16 — Theatre build and SRTM become optional — CLOSED

**Closed 2026-12-29.** Merged from `feature/wm-m16`, integrated by user direction on self-review
(non-agentic workflow). Verdict: `plans/wm-m16/review.md`.

- [x] **WM-M16 — a fresh clone runs on gathered data alone; SRTM and the full-theatre build are no
  longer required.** Raised 2026-12-28 (user, WM-B21).

  Why: the goal of [[WM-B21]]: no external downloads and no 80 min build for core use.

  Scope: setup and run documentation without the build; the build pipeline kept as an optional import.
  OSM stays opt-in for forest and extra names (no DCS call sees trees). Without it, forest hides no
  area-check target (`plans/wm-m14/review.md` F5); the docs say so. Design: `plans/wm-b21/plan.md`.

  Depends on: [[WM-M12]]–[[WM-M15]].

  Delivered: `world-model/RUN.md` around gathering; `tools/import_osm.py` (optional OSM import:
  landcover, water, coastline, named places; settlements dropped); `run-world-osm-import.sh`
  replaces `run-world-build.sh`; full build documented as deprecated.
