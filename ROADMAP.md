# Petrobrain — Roadmap

## Goal

Believable crew interaction in the single-player DCS World flight simulator. Code owns truth; models own interpretation and language. See `docs/concept/PETROBRAIN_SYSTEM.md`.

## Priority order

The standing queue resumes at [X-T29](todo/todo/X-T29.md) following [X-T33](todo/todo/X-T33.md).

Merged, DoD-complete scope is closed. Routine flight/use feedback is collected in batches and triaged as new observations, not an individual test queue. Never claim an unperformed test passed.

## Status by subproject

| Subproject | Phase | Last milestone done | Next | Roadmap |
|---|---|---|---|---|
| World Model | Theatre query service | WM-M17 (2026-12-30) | — (WM-M18 deferred) | [`world-model/ROADMAP/`](world-model/ROADMAP/world-model-roadmap.md) |
| Aircraft Layer | DCS I/O | AC-8 (2026-10-16) | AC-9 (VOIP key triggers) open; backlog | [`aircraft-layer/ROADMAP/`](aircraft-layer/ROADMAP/aircraft-layer-roadmap.md) |
| Body Layer | Active crew runtime | BL-18 (2026-12-23) | X-T29; BL-15, BL-21 (Mi-8), BL-22 (Gazelle) and BL-23 (Ka-50) open, BL-8 deferred | [`body-layer/ROADMAP/`](body-layer/ROADMAP/body-layer-roadmap.md) |
| Brain Layer | Async model peer | BR-2 (2026-12-23) | Flight feedback in batches | [`brain-layer/ROADMAP/`](brain-layer/ROADMAP/brain-layer-roadmap.md) |
| Audio Adapter | TTS and intercom | AA-6 (2026-10-20) | AA-4.7 | [`audio-adapter/ROADMAP/`](audio-adapter/ROADMAP/audio-adapter-roadmap.md) |
| Mission Interpreter | Shared LAN mission brief | MI-10 (2026-12-15) | MI-B8, MI-B11 | [`mission-interpreter/ROADMAP/`](mission-interpreter/ROADMAP/mission-interpreter-roadmap.md) |
| Raster Chart Viewer | Standalone LAN chart | RC-5 (2026-12-15) | RC-B13; see backlog | [`raster-chart-viewer/ROADMAP/`](raster-chart-viewer/ROADMAP/raster-chart-viewer-roadmap.md) |
| Wingbrain | Lifecycle, flight control, radio commands, independent perception, attack control | WB-2..WB-5 (2026-12-24), WB-6..WB-7 (2026-12-25), WB-10..WB-15 (2026-12-27) | — | [`wingbrain/ROADMAP/`](wingbrain/ROADMAP/wingbrain-roadmap.md) |
| Radio | Simulated intra-flight radio | RA-3 (2026-12-29) | — | [`radio/ROADMAP/`](radio/ROADMAP/radio-roadmap.md) |
| Launcher | Helper | X-B40 | — | [`todo/backlog/X-B40.md`](todo/backlog/X-B40.md) |
| dcs-coords | Shared math | Coordinate refactor (2026-12-11) | — | `dcs-coords/` |

Update affected entries and this table on milestone merges. Keep only current state. Historical details: `docs/LEAN_REFERENCE.md`.
