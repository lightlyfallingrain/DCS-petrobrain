# MI-7 — Mission reading from the briefing

- [~] **MI-7 — Mission reading from the briefing: the pilot's printed brief and Petrovich's mission
  data, both limited to what the player's own side knows.** #status/in-progress Opened
  2026-12-07 from the first live run of BL-15 Stage 2's briefing autostart. Branch
  `feature/mi-briefing-reading`. Plan `plans/mi-briefing-reading/plan.md`; explore notes and the
  user's own briefing layout in `plans/mi-briefing-reading/explore-notes.md`; goal check
  `plans/mi-briefing-reading/alignment.md`.

  Facts come from the mission file by code: date and time, weather, loadout, radio presets, nav
  table in true courses, bullseye, own-side flights and their waypoints. The model only turns the
  author's own side's prose into the brief's narrative sections. Hidden and late-activation units
  never give a position; their types feed a per-side unit-type prior for future identification.
  The map legend is asked of the pilot. Fog of war for visible enemy units is a later stage.

  Also removes a defect on `main`: `filter/threat_signals.py` reports the player's own side's
  hidden units as threats (Flaming Aleppo: armor "near Abu adh-Dhuhour Air Base", the player's own
  home base).
