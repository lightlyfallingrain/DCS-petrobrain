# Lua unit visibility and detection

Role — Implementer
Revision — 5af668dbd73caac8f415f37d2801e9fe0fe02707
Verdict — Implemented and ready for independent review

- U1 and E1. Crew rules use Petrovich. Wingman rules use the individual scoped actor. Tests exercise Lua actor dispatch, unavailable actor handling, mission resets and actor retirement.
- E2. `can_see_unit` combines the cockpit mask and current DCS LOS. Fixtures exercise each obstruction, geometry before acquisition, independent wingman rays, ordinary-ray priority across polls, rejection of late replies, fog isolation and budget rotation.
- U2 and E3. `is_detected` and `is_deteceted` use the observer's current visual acquisition. Tests cover the player acquisition cap and continued detections after emission deduplication, and wingman detection loss while belief observations persist.
- The optional mission-ID companion is capped at 32 KiB and is dropped first under UDP size pressure. Tests cover exact IDs, collisions, stale data and legacy companion preservation. The API guide documents sampled LOS coverage and the optional feed requirement. Incoming-fire behavior remains open under BL-B185.

Body-layer checks passed with 4,400 tests passed, one skipped, ten deselected and four expected failures. The focused body group passed 429 tests, and the final wingman group passed 29 tests including rotation. Aircraft-layer checks passed 237 tests, with 25 focused wire tests. Both subproject checks passed format, lint and types. All 14 shipped Lua rule files, generated defaults and Lua 5.1 syntax for the Hook and its embedded chunk passed. Verification was offline. The independent DoD stage will run the full suites.

Next action — Independently review the committed source and regression evidence.
