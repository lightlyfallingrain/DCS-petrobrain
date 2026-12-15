# RC-5 — Kneeboard sync: mission layers and drawings shared across devices

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [~] **RC-5 — Layers and drawings made on one device (the planning table, a large screen) are
  seen and further edited on another (the kneeboard, a tablet in flight), with a small delay.
  The chart viewer has two modes chosen by the URL: `?mission=<short key>` puts it in mission
  mode, where the mission's layers and drawings live on the server, on disk, and are shared; no
  key leaves it a standalone tool whose layers and drawings live in the browser's
  `localStorage`.** #status/in-progress Filed 2026-12-15 by user direction; branch
  `feature/kneeboard-sync`. Brief page side: [[MI-10]].

  *"On computer I create the plan (= large planning table), then in flight I have the kneeboard to
  look at and check what I planned (tablet) with tools so I can mark things down during the
  flight."* (user, 2026-12-15)

  Shared: layers and drawings. Per device: every tool, pan/zoom. Use is sequential, so
  last-writer-wins per item is enough. A mission key the server has not seen starts with one empty
  layer; the standalone layers are hidden, not deleted. Decisions and the user's words:
  `plans/kneeboard-sync/explore-notes.md`.
