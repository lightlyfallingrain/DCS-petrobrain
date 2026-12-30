# Lua flight unit IDs

Architect reviewed `e1000c4b250027717c00ec861b99e77c6ee44391`. Verdict **READY FOR IMPLEMENTATION**. See [aligned expectations](alignment.md).

## Design

1. Extend the existing census rows with an optional final tab-separated ID. The player header carries `player:getID()` and each other row carries `u:getID()`. Keep the old fields and flight slots. A missing ID leaves the old row shape or an empty field. On recovery, retain the original player name and member slots. Read the player's ID only if `world.getPlayer()` still identifies that aircraft. Read each surviving row's ID from the same unit that passes the existing replay checks. Preserve collector replay acceptance and the steering map.
2. Parse old and extended rows in `schema.flight_roster`. Give the player and member IDs optional fields `player_unit_id` and `unit_id` in the existing roster response. Omit unknown IDs. Accept positive decimal integers in the exact Lua numeric range and treat unusable optional IDs as unknown so identity availability cannot interrupt the roster. Older hook payloads still work with the updated collector. Deploy the updated collector with the updated hook.
3. Derive rule identities from the manager's accepted mission roster. Use the existing AI membership validation and join each ID to the matching active member by unit name and flight slot. Keep identity out of decisions to start, stop, or steer wingbrains. Publish the player ID even with no active wingbrains. The rule view must match the runner's current mission sequence, including between runner mission adoption and the manager poll. Stop or missing/mismatched roster data clears the identity view. Filter members after the poll's removals. Preserve the existing link-loss lifecycle grace period while treating a failed roster read as unavailable for these readers.
4. Bind `param.player_unit_id()` and `param.wingbrain_unit_ids()` through the live action context. The first returns the mission roster's player ID or `nil`. The second creates a genuine Lua table each call, keyed by numeric flight number with the numeric ID as its value. Unknown IDs and inactive slots are absent. Document sparse iteration with `pairs` and distinguish mission-scripting IDs from Export object IDs. Leave combat contacts, belief, action tools and effectors outside this data path.

## Verification

- Run hook and embedded chunks with Lua 5.1. Extend the census and recovery fixtures for player and member IDs, solo flight, missing or different player during recovery, and a surviving member with an unchanged slot. Verify modern and legacy payloads through the existing schema and loopback roster tests.
- Run a real Lua rule using the manager-backed context for player and sparse member IDs. Cover a human slot, an unavailable ID, member removal, mission mismatch or stop, and fresh tables isolated from Lua mutations. Run affected subproject checks, then independent review and DoD.

## Decisions requiring user input

None. The selected ID and API conventions follow the aligned expectations. The scope is the existing mission roster lifecycle, whose same-sequence recovery datagrams only bootstrap a missing roster in the collector.
