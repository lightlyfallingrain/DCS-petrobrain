# RC-5 — Kneeboard sync: mission layers and drawings shared across devices

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [x] **RC-5 — Layers and drawings made on one device (the planning table, a large screen) are
  seen and further edited on another (the kneeboard, a tablet in flight), with a small delay.
  The chart viewer has two modes chosen by the URL: `?mission=<short key>` puts it in mission
  mode, where the mission's layers and drawings live on the server, on disk, and are shared; no
  key leaves it a standalone tool whose layers and drawings live in the browser's
  `localStorage`.** #status/done Filed 2026-12-15 by user direction; branch
  `feature/kneeboard-sync`. Brief page side: [[MI-10]].

  *"On computer I create the plan (= large planning table), then in flight I have the kneeboard to
  look at and check what I planned (tablet) with tools so I can mark things down during the
  flight."* (user, 2026-12-15)

  Shared: layers and drawings. Per device: every tool, pan/zoom. Use is sequential, so
  last-writer-wins per item is enough. A mission key the server has not seen starts with one empty
  layer; the standalone layers are hidden, not deleted. Decisions and the user's words:
  `plans/kneeboard-sync/explore-notes.md`.

  **Done 2026-12-15, Stages 1-4 (raster-chart-viewer's own side of this milestone), DoD PASSED
  against `543d2539`; merged to `main` as `bd795f3d`.** `plans/kneeboard-sync/plan.md`'s own stage list: 1 (stroke ids,
  standalone persistence to `localStorage`), 2 (`MissionLayerStore` + `ops`/`layers` routes), 3
  (mission-mode sync wiring: poll, apply, amendment rules), 4 (`sheets.py`/`hq-sheets.js` re-keyed
  from per-terrain to per-mission, `send_test_sheet.py --mission`). Reviewer APPROVED after one
  required-fix round (`plans/kneeboard-sync/review.md`: an unsequenced-ops race closed with a
  client-side FIFO send queue, plus test coverage added for two previously-untested snapshot
  amendment rules). Security deep analysis found and the same pass fixed a Required Fix
  (`[[RC-B14]]`, `apply_ops`'s O(document size) copy-on-write cost, now O(batch's own touched
  layers) with a per-layer JSON cache, ~9-24x measured speedup) and opened one accepted,
  not-a-blocker backlog item (`[[RC-B13]]`, no cap on distinct mission-key stores). Performance
  Reviewer: APPROVED — MONITOR (full-document reserialize-on-every-write/poll is the one real,
  gradual-not-broken risk; `[[RC-B4]]`-shaped backlog recommended, not filed as blocking).

  **Stage 5 (the brief page's own side, [[MI-10]]) is not built** — its implementer was stopped
  mid-session by an API safety stop and will finish in a separate session; per root `CLAUDE.md`,
  a blocked stage is not waited for, so this milestone's own scope (Stages 1-4) closes now.

  **Stage 6 (two-device LAN acceptance, overall) live check not recorded.** Not performed by the user yet.
  Until `[[MI-10]]` lands, mission mode is testable by hand: open the chart viewer on two devices
  with the identical `?mission=<12 lowercase hex characters>` URL (anything matching that pattern
  works — the server creates the store on first write) and confirm a stroke/layer drawn on one
  appears on the other within ~1.5-3 s. Card: `docs/acceptance/2026-12-15-rc5-kneeboard-sync-card.md`
  (published: https://claude.ai/artifact/Mm2qBMz8DxyiPD6jwJr79H). DoD report:
  `plans/kneeboard-sync/dod.md`.

  **2026-12-15: `[[MI-10]]` landed** — the brief page's Map tab now passes `?mission=` itself, so
  Stage 6 is flown together with MI-10's card: `docs/acceptance/2026-12-15-mi10-kneeboard-sync-card.md`
  (https://claude.ai/artifact/Qm8tfpMD5u7maJikxsLysu), block 6.
