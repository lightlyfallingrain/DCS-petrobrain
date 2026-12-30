# Coordinate-based rule actions

Architect · READY TO IMPLEMENT · `2b02854a918a38e2c21d14486c239d7942bacc01`

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Goal and acceptance

Implement E1–E5 in `alignment.md`. Mark and waypoint lookups provide a coordinate and, for scans, DCS ground height. Preserve spoken registrations and readbacks, offset precision and provenance, and existing steering and scan behavior. Keep the documented source-specific APIs as compatibility adapters over the same mechanisms.

## Design

1. **Translate then add.** Add `c:translate(bearing_deg, distance_m)` through `_COORD_PRELUDE` and the bounded conversion registry. Factor the existing UTM offset math out of `mission_memory/mark_geometry.py` so translation is pure and `offset_from_mark` still applies the existing region check for legacy and ownship callers. Keep the origin's natural UTM zone, full DCS coordinate precision and current bearing and distance limits. Translate without needing the origin's height. `mark.add(c [, label [, anchor]])` accepts `offset` provenance explicitly, uses the exact translated point and retains `OFF_MAP` when the theatre or built region cannot accept it. Existing ordinary calls keep whole-metre rounding, `rule` provenance and existing failures. Both use a shared write path with the region check and elevation request. Reject unsupported provenance values and nonfinite coordinates before writing. The shipped `set_mark_from` resolves one record, translates its `coord`, and calls `mark.add` with offset provenance. Preserve the mark index validation distinction by letting the strict mark lookup reach the existing action validator for flight and offset. Scans keep the current numbered refusal for the same out-of-range value. Waypoint zero remains valid.
2. **Scan a coordinate and height.** Use a shared `tools.scan_at(coord, ground_alt_m, radius_m)` over existing numeric `point.scan`, with the current rounding, radius default and range refusal. A shared lookup in `tools.lua` returns `coord` and DCS ground height or speaks the existing missing or pending-height refusal. Point scans use this pair, and corridor endpoint resolution feeds it into the existing generic line actions with current rounding, width handling, lookup order and moving ownship endpoint. Keep mark OBSERV advice and waypoint speech in their rules. Numeric scan action contracts and policies stay intact.
3. **Fly to a coordinate and speak a label.** Add `flight.fly_to(coord [, label])` using the existing validated action mechanism and the live runner ownship sample. Use `flight_control` as for current commands. The generic console method starts the current standing goal with a coordinate snapshot and an arrival label, defaulting to `point`. The mark and waypoint rules share a Lua helper that resolves one coordinate and passes a plain `mark N` or `waypoint N` label. That label is speech metadata only. Keep the existing digit formatting on the initial readbacks and the exact named arrival line. Have old `mark.fly_to` and `waypoint.fly_to` forward resolved positions to the same implementation. Keep the steering algorithm, tuning keys, cancellation and flight-authority machinery.

## Implementation and verification

- Implement coordinate and action adapters, then the Lua composition and API documentation. Patterns, navigation policy, radio delivery and ownship sampling are outside this work. Compare the exported registrations byte for byte with the fixture and refresh the command map hash when Lua changes.
- Exercise the generic operations from a standalone Lua coordinate and through the shipped handlers. Cover a non-integral origin and destination with offset provenance and one height request, off-map with no write, missing references and the mark-zero distinction, waypoint zero, pending height for offsets/flight versus scans, unchanged point/corridor outputs, legacy Lua entry points and flight in both modes with no controls, arrival, and route replacement cases. Run body-layer and Lua checker verification.
- Review validated coordinate and label boundaries, exact offset versus existing mark addition rounding, one lookup per endpoint, and label retention through goal updates. The design implements E1–E5 without changing the agreed player experience. Reassess with Goal Aligner if the implementation requires a consequential behavioral change.

## Decisions Requiring User Input

None. Next action is implementation and verification.
