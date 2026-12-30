# Lua formation controls

Implementer verdict **IMPLEMENTED**, code revision `fb258e4cc2e83f6ac67d26517f052469a1467e2f`. Ready for independent re-review.

- E1 shares the flight preset between Lua and radio, with readback of the requested preset.
- E2 supplies bounded forward, right and up slot goals and immediate readback. Setters opt the addressed member into Wingbrain guidance in any configured mode.
- E3 accepts current flight slots or DCS mission unit IDs, including leads outside the flight. Known cycles and self-follow are rejected. The hook checks lead identity and releases unavailable guidance. External ID lookup refreshes at most once per five model seconds when the named aircraft is unavailable.
- E4 and E5 reuse rejoin and retain detach across independent tasks. Rejoin clears detach and restores the assigned lead and slot or the controller's default. Capturing a free wingman's detach course requires current own-flight data.

Custom follow now refreshes a cached waypoint when its altitude falls below the updated terrain floor. The static terrain-step test reproduced the missed 15 m correction before the fix and verifies that the deadband still suppresses the subsequent 15 m descent.

Aircraft-layer changed-file verification passed all 161 selected tests, including the 74 Lua hook tests. Lua 5.1 syntax passed. The unchanged body-layer passed changed-file verification on `de7f69cf03d257da998e0c24d436231ca5bbe10f` (3,906 passed and four expected failures), including all 100 focused formation, radio and lifecycle tests. The shipped checker passed all 14 rule files. The command map and roadmap consistency checks passed. Live DCS was outside this verification.
