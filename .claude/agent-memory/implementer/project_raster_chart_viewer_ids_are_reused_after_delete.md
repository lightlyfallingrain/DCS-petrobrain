---
name: project-raster-chart-viewer-ids-are-reused-after-delete
description: drawing.js layer/stroke ids (L<n>/S<n>) are the next unused id among what currently exists, not a forever-incrementing counter -- deleting then re-adding legitimately reuses an id
metadata:
  type: project
---

In `raster-chart-viewer/static/drawing.js`, `nextLayerId(store)` (and, since RC-5 Stage 1,
`nextStrokeId(layer)`/`mintStrokeId` in `mission_layers.py`'s client/server mirror) scan the
*current* list for the highest existing `"L<n>"`/`"S<n>"` and mint one past it. This means an id
is **not** permanently retired once minted -- `deleteLayer`'s own comment states the convention
directly: *"ids are internal, nothing outside the store refers to a deleted one"*. Deleting the
highest-numbered item and adding a new one reuses that exact id.

Consequence for tests: don't assert "a freed id is never reused" -- that's the wrong expectation
and will fail against correct code. `mission_layers.py`'s own test for deleting the last layer
(`test_delete_last_layer_leaves_a_fresh_one`) asserts the fresh layer's id **is** `FIRST_LAYER_ID`
(`"L1"`) again, not that it differs. A first draft of an analogous stroke-id test (RC-5 Stage 1,
`plans/kneeboard-sync/`) wrongly assumed ids were forever-unique and had to be corrected to match
this existing, intentional convention.

This also means two independently-operating devices in mission mode (RC-5's drawing-sync, one
`MissionLayerStore` per mission key) can in principle mint colliding ids for content neither
server-side `mission_layers.py` nor client-side `applyMissionSnapshot` tries to arbitrate -- out of
scope by the plan's own "last-writer-wins... sequential use in practice" licensing, not an
oversight.
