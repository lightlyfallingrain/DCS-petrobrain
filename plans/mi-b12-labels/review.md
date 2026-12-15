### Review Summary

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

**Self-review** (non-agentic mode), from the diff on disk. Plan decisions: U1 1200 m — built,
tested; U2 categories via the existing `type_prior` table, max 3, "armor" — built, tested (7 cases);
U3 callsign → type → none — built, tested.

- Correctness: labels share their sheet's colour; WP numbering is row index = the nav table's
  `WP<i>`; allied flights carry no WP labels; draw-allied's counts exclude labels (would otherwise
  have doubled — caught while implementing). Text is clipped and cleaned before the viewer's own
  validation, so a long callsign cannot refuse a whole sheet.
- Schema: `unit_types` is additive with a default, so stored readings still load; the label code
  falls back to `unit_type` for them.
- Reuse: `op_class_for` is the existing table, made public; no second classifier.
- Modified tests are today's own, changed only where they pinned an exact mark list.

### Required Fixes
None.

### Optional Refinements
- An unmapped ground type reads as its raw DCS name (e.g. `KAMAZ Truck`); grows with
  `type_prior`'s table.
- A label anchored off the chart's fit refuses its whole sheet (plan "Risk"), accepted.

### Verdict
APPROVED

### Review Confidence
Full read. Self-review.
