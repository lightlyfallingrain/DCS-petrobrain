# Implementation

Implementer · READY FOR REVIEW · `4ab1f6553ab0b6391790a71688ca78352a47f9f1`

- E1–E3. Numbered offsets resolve one coordinate, translate in the origin’s UTM grid, and create an offset mark with full precision. The region check precedes the write and elevation request. The existing numbered APIs use the same geometry and write paths. Ordinary Lua mark creation keeps whole-metre rounding.
- E2, E4. Point scans share coordinate and ground-height lookup, radius validation and point scanning. Corridor scans use the same endpoint lookup and still pass rounded ground positions to the existing actions. Numbered refusals, radius and width behavior, and OBSERV advice are preserved.
- E2, E5. Numbered flight uses one location and an arrival label. The generic and compatibility entry points start the existing steering goal, which holds a coordinate snapshot and uses the existing gates, mode dispatch and cancellation paths. Flight accepts finite mark coordinates beyond the scan limit. Regression tests exercise that case through the shipped rule, reject nonfinite flight coordinates, and cover both modes, no-controls refusal and arrival after route replacement.

Changed-file verification passed format, lint, types and collection, with 3,922 passed, 6 deselected and 4 expected failures. All 135 focused tests passed. The Lua checker passed for 14 files. The staged Lua hook passed on the Lua implementation commit. The exported rule registrations matched the baseline and tracked fixture byte for byte, and the 89-token command map is current.

The implementation follows the design. Successful mark and flight calls were exercised by offline integration tests. No simulator session was used. Next action is independent review.
