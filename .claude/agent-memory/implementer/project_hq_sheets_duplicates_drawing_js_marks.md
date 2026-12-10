---
name: project-hq-sheets-duplicates-drawing-js-marks
description: raster-chart-viewer's hq-sheets.js deliberately duplicates drawing.js's mark-validation logic and layer-id minting rather than requiring it cross-module, and reaches the live store only through three narrow drawingController methods -- the pattern to follow for the next browser-only module that needs to mutate drawing.js's store from outside
metadata:
  type: project
---

Implementing `plans/hq-chart-layers/plan.md` Stages 3+4 (`[[RC-4]]`) in `raster-chart-viewer`
established a pattern worth reusing if another module needs to touch `drawing.js`'s store from
outside it:

1. **Duplicate small, self-contained validation/geometry rather than requiring cross-module in the
   browser.** `hq-sheets.js`'s `parseOneHqMark`/`parseHqMarks` is a near-verbatim copy of
   `drawing.js`'s own (same mark kinds, same colour allow-list, same finite-number bounds), and
   `nextLayerId` too. This is the same choice `chart-tools.js` already made for
   `projectPointOnSegment`/`distanceToEdge` (`raster-chart-viewer/CLAUDE.md` "Testing") — each
   module's `node --test` suite stays independent of the others', at the cost of the two copies
   needing to agree on the wire's field names (see `[[feedback-js-mark-field-rename-round-trip-bug]]`
   for the one way this already went wrong).
2. **A module that needs to mutate the live store gets a narrow, named door, not the store
   itself.** `listLayers`'s own comment says "never the layers themselves, so a caller cannot
   mutate strokes by holding this" — but the plan's own `mergeSheets(store, serverList)` signature
   needs exactly that. Resolved with three `drawingController` methods: `hqMergeTarget()` (the
   live store, or `null` while disabled), `finishHqMerge(addedLayerIds)` (persists, redraws, starts
   the L9 roll for each), `hasActiveStroke()` (so a caller can defer a store mutation while the
   player is mid-stroke). The pure `mergeSheets` itself stays entirely inside `hq-sheets.js`,
   called by its own DOM-wiring half, never by `drawingController`'s — avoids a reverse,
   load-order-sensitive dependency (`drawing.js`, loaded first, reaching into a later-loaded
   module's export by late-bound global lookup).
3. **A page-level write-back (binning an HQ layer) goes through a plain `fetch` in `index.html`
   itself, fire-and-forget, at the existing delete/drag-to-trash call site** — not through either
   module's controller. `listLayers` grew one extra read-only field (`hqSheetId`) so the page can
   tell an HQ layer apart without reaching into the store, the same shape its existing fields
   already have.
