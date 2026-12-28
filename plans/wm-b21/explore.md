# WM-B21 exploration

Petrobrain is a single-player DCS World simulation add-on; nothing controls real hardware.

## Goal (user, 2026-12-28)

No prebuilt whole-theatre store. Gather world data from DCS during flight, where the player actually
flies, into a persistent per-theatre store. Unused areas cost no storage and no build.

- Lua queries raw data only; no processing in Lua. The aircraft layer forwards it; world-model
  processes it in its own service as it arrives.
- Query only what world-model does not hold yet.
- Recursive snail-grid gathering keeps the frame cost small. Target: the player's one-digit snail
  cell (for example `CG 5`). Start at the player's leaf cell (for example `CG 5-1-2-3-4`), take its
  siblings (wrapping round to 1–3), pop up a level, descend into the next cell, repeat until `CG 5` is
  covered. Leaf depth: the largest cell whose single query has minimal FPS cost (for example depth 5).
- Elevation on a fixed grid, for example 100 m. Roads, airfields, beacons, settlements, terrain type,
  forest if possible.

## Earlier decision kept

2026-12-27: option B (DCS first, OSM opt-in for forest and extra names). The goal above refines B:
everything DCS can supply is gathered live and kept.

Design and open decisions: [plan](plan.md).
