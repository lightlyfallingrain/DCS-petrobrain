---
name: js-mark-field-rename-round-trip-bug
description: a parser that renames a wire field to camelCase on the way in, when the same object is later serialized straight back out (plain JSON.stringify) and re-parsed by the same parser, breaks the round-trip silently unless the rename is undone symmetrically -- keep the wire's own field names end to end instead
metadata:
  type: feedback
---

While implementing `raster-chart-viewer`'s HQ chart layers (plan Stage 4, `[[RC-4]]`,
`plans/hq-chart-layers/`), `parseOneHqMark` (in both `static/drawing.js` and the deliberately
duplicated copy in `static/hq-sheets.js`, see `[[project-hq-sheets-duplicates-drawing-js-marks]]`)
first renamed the server's wire fields to camelCase on the way in: `radius_px -> radiusPx`,
`width_px -> widthPx`, `size_px -> sizePx`. `serializeStore` is a plain `JSON.stringify(store)`
with no matching rename on the way out, and the *same* `parseOneHqMark` is what re-parses a
sessionStorage value on reload. Reloading the page would have silently dropped every HQ mark's
radius/width/size, since the stored JSON's keys (`radiusPx`) never matched what the parser
looked for (`radius_px`).

Caught immediately by a round-trip test (`parseStore(serializeStore(store))`, asserting the mark
survives) going red for the right reason on the very first run — not found by reading the diff,
not found by the type checker (there is none for this JS), only by actually running the full
serialize-then-parse cycle once.

**Why: a one-way rename invisibly assumes a matching rename exists on the other side of a
round-trip.** It did not here, because the "other side" was `JSON.stringify`, which has no
field-name policy of its own — it just echoes whatever keys the object already has.

**How to apply:** when a parser's output feeds something that gets serialized and later re-parsed
by the *same* parser (sessionStorage, a cache file, anything symmetrical), keep the wire's own
field names throughout rather than renaming on the way in — there is no symmetrical rename on the
way out to match, and nothing will tell you they drifted except an explicit round-trip test. If a
style rename is wanted, it has to happen at a boundary that is provably one-directional (e.g. right
before use, never stored), or the serializer has to apply the inverse rename explicitly.
