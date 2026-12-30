# Lua formation controls

DoD verdict **PASSED** at `570f4996f640ec4d8379e95177b434b0b235762c`. Ready for local integration into `main` at `a74c6809b902910dbba224156af4b175b7b63f2e`.

## Requirements

- E1. Lua selects and reads the shared formation preset. Native dispatch coalesces pending Lua changes to one send per crew poll and preserves the radio contract.
- E2. Each AI wingman has a readable, bounded forward, right and up goal. The hook rotates horizontal offsets with the aircraft it follows and refreshes the waypoint when terrain clearance rises within the usual deadband.
- E3. Lua accepts a flight slot or a mission unit ID as the lead. The hook supports aircraft outside the player's group and releases unavailable guidance. Readback supplies both identifiers when known. Tests cover identity, AI recipient scope, cycles and mission changes.
- E4–E5. Detach preserves the assigned lead, the slot and any independent task in progress. Rejoin clears detach and restores the assigned formation goal. The existing radio element paths remain covered.

## Verification

- Traced runtime wiring from the Lua namespace to the manager, collector schema and mission hook. Both reviews approve the current source, including the terrain and transport fixes. The accepted-items ledger has no numbered decisions. E1–E5 were checked directly.
- Independently passed format, lint, types, test collection and changed-file checks. Body-layer passed 3,914 tests with four expected failures. Aircraft-layer passed 161 tests, including the Lua 5.1 hook fixture. The hook syntax, 14 shipped-rule checks, generated defaults, command map, roadmap and Git whitespace checks passed.
- Verified completed full-suite runs against identical subproject trees. The body-layer run at `7cf79bb5637dab0d4a2803bfa6e1ce37e23937b2` passed 5,383 tests with four expected failures. The aircraft-layer run at `fb258e4cc2e83f6ac67d26517f052469a1467e2f` passed 2,518 tests with six skips and twelve expected failures.

The API guide documents the new actions and the external-lead example. WB-B11 records the Lua functionality. Its existing live formation-mode comparison remains open. Verification was offline.
