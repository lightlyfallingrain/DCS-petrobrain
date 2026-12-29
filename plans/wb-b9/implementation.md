# WB-B9 · Implementation

Implementer · base 6f92d844 · Ready for independent review

- **U1 / E1 / E2.** From One in a four-ship, radio heading, speed, altitude and rejoin to Three address the second element. Four must have heard the transmission, both members must be current and ready, and Three reads back queue acceptance. Both goals take omitted values from Three. Two receives no goal from that order. Direct Four, out-of-context Three and flight addressing keep their existing recipient selection.
- Flight-wide calls queue the eligible recipients as one batch so a replacement of both paired goals does not transiently release one aircraft. Individual replacement or roster loss retires the old paired goal for the partner. Delivery still retries by aircraft, so a failed aircraft-layer request can delay one member.
- **E3.** Cover Me, cover roles and coordinated attacks remain deferred to WB-B4. The existing attack abort command keeps its individual address. The new rejoin rule was added to the generated speech fixture.
- Body-layer format, lint, type and collection checks passed, with 282 targeted tests passed. Audio-adapter equivalent checks passed, with 100 radio channel tests passed. The Lua and wording checks passed for all 13 rule files. Final body-layer type and 13 acceptance and rule fixture tests passed after preserving the fallback refusal semantics.
- DCS trajectory through a paired turn remains unverified. The commands share steering values and reuse per-aircraft waypoint execution.

Next action is independent review and full subproject checks.
