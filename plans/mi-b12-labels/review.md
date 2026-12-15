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

---

## Review 2 — amendments 1–4 (2026-12-16), at `5d397975`

**Self-review** from `git diff d32cb269..HEAD` (MI `chart_route_sender.py`, `server.py`,
`briefing_facts.py`; viewer `sheets.py`, `hq-sheets.js`, `drawing.js`; tests both sides).

- Tags: geometry correct for the axis convention (x north, y east; text runs east from a
  vertically centred anchor) — box on the far side of the tag point from the leader, lines stacked
  north to south, width from the longest cleaned line. Zero-length first leg handled.
- `shape_count` keeps draw-allied's counts to routes and circles; relies on tag lines using
  `TAG_LINE_WIDTH_M` ≠ `LINE_WIDTH_M`, stated in its docstring and covered by tests.
- Ground callsign: additive `FriendlyGround.callsign`, reuses `_callsign_display`; tested.
- Viewer `fill`: named only (`backdrop`), never a caller colour/alpha; closed-polyline check;
  survives restart and the page's own store round-trip; unknown fill drops the mark on the page
  (same posture as an unknown colour). Old MI/new viewer and new MI/old viewer both degrade to "no
  backdrop", no error.
- Cross-subproject: MI ↔ viewer stays HTTP/JSON; no import added.
- Tests: viewer node 359 pass; viewer pytest 475 pass, 1 fail —
  `test_put_fit_gate_not_passed_is_409_and_not_written`, **a macOS-only artefact**: it asserts
  `Syria-32m.json` does not exist beside an existing `syria-32m.json`, and macOS's filesystem is
  case-insensitive (checked: `Path("…/Syria-32m.json").exists()` is `True` when only the lowercase
  file exists). Not this branch's code. Passes only on a case-sensitive filesystem (Linux, WSL's
  own ext4); Windows' NTFS is case-insensitive too, so it likely fails there as well — unverified.
  Worth its own backlog item.
  MI full suite 582 pass.

### Required Fixes
None in code. Doc: plan "Risk" said "≤ ~1.2 km" — stale since tags sit 4 km out; rewritten
(fixed in this commit).

### Optional Refinements
- Dropping only an off-chart tag instead of refusing the layer (see plan Risk).
- The FPL's WP labels are still plain text beside the circle; the user has not asked for tags there.

### Verdict
APPROVED

