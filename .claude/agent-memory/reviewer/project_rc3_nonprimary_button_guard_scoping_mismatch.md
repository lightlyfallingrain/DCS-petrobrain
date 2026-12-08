---
name: project_rc3_nonprimary_button_guard_scoping_mismatch
description: RC-3 third pass -- drawing.js's isNonPrimaryMouseButton checks e.originalEvent.button for every pointer type despite its name and comment, while chart-tools.js's equivalent guard is scoped to e.pointerType === "mouse" only. A pen's barrel-button press (Pointer Events button===2 while the tip is in contact) would be silently refused by drawing.js but not blocked from grabbing a tool in chart-tools.js. Optional, not required -- no accepted decision covers pen barrel-button behaviour.
metadata:
  type: project
---

Found reviewing `8c2bd6e8` (RC-3 third pass: chart-anchored tools, U25 "right-click selects hand").
Both `raster-chart-viewer/static/drawing.js` and `static/chart-tools.js` added a guard to keep a
non-primary mouse button (a right-click) from starting a stroke / grabbing a tool, so the
`contextmenu` listener can switch to the hand tool cleanly first. The two guards are scoped
differently:

- `chart-tools.js`'s `onPointerDownCapture`: `if (e.pointerType === "mouse" && e.button !== 0)
  return;` — explicitly mouse-only.
- `drawing.js`'s `isNonPrimaryMouseButton(e)`: `e.originalEvent && typeof
  e.originalEvent.button === "number" && e.originalEvent.button !== 0` — checks `.button` for
  **any** `pointerType`, despite its own name and comment ("Touch and pen have no secondary-button
  concept and are unaffected") claiming otherwise.

Per the W3C Pointer Events spec, a pen reports `button === 2` for a barrel-button press made while
the tip is in contact (distinct from `button === 0` for the tip alone). So a pen stroke made with
the barrel button held would be silently refused by `drawing.js` (treated as "right-click", never
begins a stroke) but would **not** be excluded from grabbing/moving/rotating a tool in
`chart-tools.js` for the identical input — the two modules disagree on what counts as a
non-primary pen action.

**Why not a required fix:** U25's own text is "mouse right click selects hand tool" — pen
barrel-button behaviour is not asked for either way, and nothing in `plan.md`'s Risks section
covers it. Reported as optional in `review-3.md`.

**How to apply:** if this project's `drawing.js`/`chart-tools.js` pair (or a future third module
with the same "ignore secondary button" pattern) is touched again, prefer
`chart-tools.js`'s scoping (`e.pointerType === "mouse" && e.button !== 0`) for consistency, or
explicitly decide pen barrel-button should also be excluded everywhere and fix `drawing.js`'s
comment to match reality. More generally: when two sibling modules implement "the same" input
guard independently (no shared import, per this project's own no-build-step/duplication
convention — see `ruler.js`'s own comment on duplicating `normalizeAngleDeg` rather than
importing it), diff their conditions line by line rather than trusting that matching comments mean
matching behaviour.
