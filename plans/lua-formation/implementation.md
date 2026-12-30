# Lua formation controls

Implementer verdict **IMPLEMENTED**, code revision `de7f69cf03d257da998e0c24d436231ca5bbe10f`. Ready for independent review.

- E1 shares the flight preset between Lua and radio, with readback of the requested preset.
- E2 supplies bounded forward, right and up slot goals and immediate readback. Setters opt the addressed member into Wingbrain guidance in any configured mode.
- E3 accepts current flight slots or DCS mission unit IDs, including leads outside the flight. Known cycles and self-follow are rejected. The hook checks lead identity and releases unavailable guidance. External ID lookup refreshes at most once per five model seconds when the named aircraft is unavailable.
- E4 and E5 reuse rejoin and retain detach across independent tasks. Rejoin clears detach and restores the assigned lead and slot or the controller's default. Capturing a free wingman's detach course requires current own-flight data.

Changed-file verification passed for body-layer (3,906 passed, four expected failures) and aircraft-layer (160 passed). The focused radio, formation and lifecycle suite passed 100 tests. Lua 5.1 syntax and bridged hook fixtures passed, including rotation using a lead from another group, vertical limits, lease release and exact unit-ID round trips. The shipped checker passed all 14 rule files. The command map and roadmap consistency checks passed. Live DCS was outside this verification.
