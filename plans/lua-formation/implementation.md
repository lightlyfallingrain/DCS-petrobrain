# Lua formation controls

Implementer verdict **IMPLEMENTED**, code revision `7cf79bb5637dab0d4a2803bfa6e1ce37e23937b2`. Ready for independent re-review.

- E1 shares the flight preset between Lua and radio, with readback of the requested preset.
- E2 supplies bounded forward, right and up slot goals and immediate readback. Setters opt the addressed member into Wingbrain guidance in any configured mode.
- E3 accepts current flight slots or DCS mission unit IDs, including leads outside the flight. Known cycles and self-follow are rejected. The hook checks lead identity and releases unavailable guidance. External ID lookup refreshes at most once per five model seconds when the named aircraft is unavailable.
- E4 and E5 reuse rejoin and retain detach across independent tasks. Rejoin clears detach and restores the assigned lead and slot or the controller's default. Capturing a free wingman's detach course requires current own-flight data.

Custom follow now refreshes a cached waypoint when its altitude falls below the updated terrain floor. The static terrain-step test reproduced the missed 15 m correction before the fix and verifies that the deadband still suppresses the subsequent 15 m descent.

Lua native preset writes update requested settings immediately and queue the latest flight-scoped preset for one send per crew poll. Unavailable links and changed mission or roster scope discard pending delivery. Radio keeps synchronous transport and replies. A newer Lua request made during a radio POST retains its pending setting.

Body-layer changed-file verification passed (3,914 passed and four expected failures), including the eight preset delivery cases. Focused formation, radio and lifecycle tests passed all 108 cases. The shipped checker passed all 14 rule files, and the command map is current. The unchanged aircraft-layer passed 161 selected tests on `fb258e4cc2e83f6ac67d26517f052469a1467e2f`, including all 74 Lua hook tests and Lua 5.1 syntax. Live DCS was outside this verification.
