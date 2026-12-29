# WM-M16 — Theatre build and SRTM become optional

- [ ] **WM-M16 — a fresh clone runs on gathered data alone; SRTM and the full-theatre build are no
  longer required.** #status/open · raised 2026-12-28 (user, [[WM-B21]])

  Why: the goal of [[WM-B21]]: no external downloads and no 80 min build for core use.

  Scope: setup and run documentation without the build; the build pipeline kept as an optional import.
  OSM stays opt-in for forest and extra names (no DCS call sees trees). Without it, forest hides no
  area-check target (`plans/wm-m14/review.md` F5); the docs say so. Design: `plans/wm-b21/plan.md`.

  Depends on: [[WM-M12]]–[[WM-M15]].

  Next action: self-reviewed on `feature/wm-m16` (`plans/wm-m16/review.md`); user decides
  integration without independent DoD.
