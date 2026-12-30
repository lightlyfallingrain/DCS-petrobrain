# Implementation

Implementer · READY FOR REVIEW · `f2534aa4c5b88c0be6b1592baa5b7c6a45312d40`

- E1–E3. Numbered offsets resolve one coordinate, translate in the origin’s UTM grid, and create an offset mark with full precision. The region check precedes the write and elevation request. The existing numbered APIs use the same geometry and write paths. Ordinary Lua mark creation keeps whole-metre rounding.
- E2, E4. Point scans share coordinate and ground-height lookup, radius validation and point scanning. Corridor scans use the same endpoint lookup and still pass rounded ground positions to the existing actions. Numbered refusals, radius and width behavior, and OBSERV advice are preserved.
- E2, E5. Numbered flight uses one location and an arrival label. The generic and compatibility entry points start the existing steering goal, which holds a coordinate snapshot and uses the existing gates, mode dispatch and cancellation paths. Regression tests exercise both modes, no-controls refusal and arrival after route replacement.

Changed-file verification passed format, lint, types and collection, with 3,921 passed, 6 deselected and 4 expected failures. All 134 focused tests passed. The working-tree and staged Lua checks passed for 14 files. The exported rule registrations matched the baseline and tracked fixture byte for byte, and the 89-token command map is current.

The implementation follows the design. Successful mark and flight calls were exercised by offline integration tests. No simulator session was used. Next action is independent review.
