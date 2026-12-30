## Goal check

Goal Aligner · ALIGNED · `7a641d0571f6ad5a2e5105598ca0bc78fc51a0bb`

In the single-player DCS World video game, pilots should be able to refer to the same location through either a mark or a waypoint. Rule authors should be able to reuse each operation with a coordinate from another source. No real hardware is controlled.

- **E1 (requested)** Resolve a numbered reference once. Translate its coordinate by bearing and distance, then create the mark. Share scan and fly-to handlers across both sources. These operations should accept locations independently of a mark or waypoint lookup. Use extra data only where the operation or readback needs it. The pseudocode expresses composition, leaving names and file layout open.
- **E2 (inferred continuity)** Preserve command IDs, phrasing, gates, readbacks and early exits. Waypoint zero remains valid and has no incoming route leg. Missing references give one numbered refusal. Preserve existing index validation, including the mark-zero distinction between scanning and flight or offsets in `test_rule_waypoints_lua.py` and `test_rule_scan_mark.py`.
- **E3 (inferred continuity)** Keep grid north in the origin's UTM zone, coordinate precision and region limits. A successful offset writes one numbered offset mark and requests its own ground height. A failed operation makes no mark. Translation alone has no side effects. Today `rules/engine.py` rounds ordinary additions and `mission_memory/marks.py` distinguishes rule and offset provenance. Reusing the ordinary addition blindly would change both.
- **E4 (inferred continuity)** Point and corridor scans need DCS ground height for each fixed endpoint. Refuse when pending. Keep radius and width behavior, the moving ownship endpoint, route leg selection and the mark-specific OBSERV advice in `marks.lua` and `waypoints.lua`. Offsets and heading-only flight work while terrain height is pending.
- **E5 (inferred continuity)** Keep flight authority checks, immediate heading in both modes, steering toward the resolved location even after route replacement, cancellation, already-over response and one arrival call naming the original reference. `belief/mark_flight.py` needs the identity for speech. A waypoint's planned altitude supplies no flight target here.

Existing custom rules may use the documented APIs. Preserve compatibility where feasible. Radio delivery, ownship sampling and flight-control tuning have independent semantics outside the requested change. No unresolved user decision. Next action is architecture and a plan check for consequential changes.
