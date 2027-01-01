# Lua unit visibility and detection

Role — Implementer
Revision — 9c1cf5bd4627028d9cadeaf0dbf0d140bcd73ce5
Verdict — Review findings fixed and ready for independent re-review

- U1 and E1. Crew rules use Petrovich. Wingman rules use the individual scoped actor. Tests exercise Lua actor dispatch, unavailable actor handling, mission resets and actor retirement.
- E2. `can_see_unit` combines the cockpit mask and current DCS LOS. Fixtures exercise each obstruction, geometry before acquisition, independent wingman rays, ordinary-ray priority across polls, rejection of late replies, fog isolation and budget rotation.
- U2 and E3. `is_detected` and `is_deteceted` use the observer's current visual acquisition. Tests cover the player acquisition cap and continued detections after emission deduplication, and wingman detection loss while belief observations persist.
- The optional mission-ID companion is capped at 32 KiB and is dropped first under UDP size pressure. Tests cover exact IDs, collisions, stale data and legacy companion preservation. The API guide documents sampled LOS coverage and the optional feed requirement. Incoming-fire behavior remains open under BL-B185.

## Evidence provenance

- E2. Both endpoints of an ordinary or warm wingman ray carry the available mission IDs from scheduling through reply and cache lookup. Replacing a target under the same export key and name requires a new ray. Tests cover cached and late replies, and an observer whose ID changes or becomes unavailable.
- E2. A known Petrovich name-to-ID cutover requires a LOS sample with a current simulation timestamp and receipt after the replacement association. Tests reject older samples on either clock and establish both visibility and detection with fresh LOS.
- E3. A changed identity loses its export-key acquisition before the normal cap runs. Tests cover renamed and same-name replacements in both emission modes, continued acquisition across deduplication, and later acquisition of the new identity.
- E1 and E3. Retained wingman detections are bound to their observer's export key and mission ID. The regression advances the poll before the next scan and checks both observer replacement and uninterrupted detection.
- E2 and E3. A known cutover now requires post-cutover export geometry as well as a post-cutover LOS result. Petrovich tests exercise individually stale model time and receipt with already fresh LOS. Wingman tests hold either ray endpoint at pre-cutover geometry, then verify the next eligible ray uses the replacement coordinates.

The body-layer changed-file checks passed 4,418 tests with one skipped and four expected failures before the final guard preserved deferred rays during an unavailable observer read. At the committed revision, format, lint, source types, 150 focused tests, all 14 shipped Lua rules and generated defaults passed. The U1/U2 ledger passed. The aircraft layer was unchanged in this correction. Its implementation checks passed 237 tests, including 25 focused wire tests, and Lua 5.1 syntax passed for the Hook and its embedded chunk. Verification was offline. The independent DoD stage will run the full suites.

Next action — Independently re-review the identity and stale-evidence regressions.
