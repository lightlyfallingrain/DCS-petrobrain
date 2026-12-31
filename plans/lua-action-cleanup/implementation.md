# Implementation

Implementer worked from `e0fce9f08a1c2e150a493ff3c4aca756d886128c`. **READY FOR COMBINED REVIEW**.

- **U2.** Retired `mark.from_mark`, `mark.from_waypoint`, `mark.fly_to`, `waypoint.fly_to`, `wingman.set_radio_channel` and `wingman.request_formation`. Removed their adapters and the obsolete transmission-time retune callback. Custom rules can use checked coordinate actions, playback-completion tuning and the unified formation setter. Immediate formation delivery retains radio scope and native transport acknowledgement. Default delivery retains queueing and coalescing. The Mode 1 per-wingman goal path is retained.
- Mark existence queries retain their independence from position lookup. Navigation keeps its captured horizontal goal and arrival label. Ownship and belief-based marking use their distinct paths. The API guide includes migration examples for the retired calls.
- Initial isolated verification passed. Body-layer checks reported 4,103 passed, one skipped and four expected failures. A focused run passed 257 coordinate, navigation, formation, scan and radio tests. The shipped Lua checker, byte comparison of speech registrations with the adapter fixture, command map and diff checks passed.

Next action is combined verification against the scan-integrated tree. All verification here used offline fixtures.
