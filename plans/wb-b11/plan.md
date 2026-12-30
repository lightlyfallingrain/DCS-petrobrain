# Wingbrain formation flight

Architect · 9678b4f83ecf63b5407895cd7e1f197b8216eb16 · **DESIGNED**

Provide a selectable Wingbrain formation controller for the single-player DCS World add-on. Start with Four after an addressed steering order to Three, then use the same controller for the assembled four-ship. The native controller remains available for comparison. Alignment defines E1–E4.

## Controller and lifecycle

- Reuse the mission hook's numbered, leased wingman goals. Add a `follow` goal with a leader slot and signed forward/right displacement in metres. Validate the message on both sides. Resolve leader and follower against the current mission census at execution, including the player for slot One. Limit the supported pairs to Two→One, Three→One and Four→Three. Bind follow to live airborne units in the same group.
- Keep guidance in the mission hook alongside continuous heading steering. Use the leader's horizontal orientation to rotate the slot, then compute desired horizontal velocity from measured leader velocity plus bounded positional correction. Project it ahead into the existing one-point Mission task. Clamp speed and altitude using existing category limits. Use finite inputs, a bounded refresh cadence and a displacement or command-change threshold to limit task replacement. Clear and reset a follow task on unavailable reference or lease expiry. Never put formation geometry or coordinates in crew belief.
- Use the existing WB-B9 addressed steering dispatch. In Wingbrain mode only, Three takes the fly goal and Four takes a follow goal. A subsequent steering command to Three preserves Four's follow lease if its slot is unchanged. Record the expected goal for each member so replacing one member's task, losing a member, or leaving a four-ship releases only the still-owned paired goal. Preserve existing goal precedence and explicit rejoin. Mission rollover and shutdown clear ownership through the existing lifecycle.
- Extend the same goal to assembled Two→One, Three→One and Four→Three. Apply following to available formation members without replacing active individual assignments. Rejoin returns members to the selected formation when they are eligible. Four's detached lease becomes the normal Four→Three lease on element return.
- Use an opt-in startup controller setting for comparison and retain native by default. Keep the existing WB-B3 native group-option path. For a native detached comparison, give the heading/altitude/speed goal to Three alone and leave Four to DCS. The WB-B9 three-only probe observed Four stay near One during departure and later turn toward Three, so native detached formation success is a test result to collect. Preserve existing WB-B9 default dispatch unless the comparison mode is explicitly enabled. Reuse the existing formation request to select the Wingbrain shape. Use normal spacing by default and accept an optional tight/normal/spread modifier.

## Slot geometry

Represent slots Two, Three and Four as horizontal offsets relative to One in one table per aircraft category. Derive Four's displacement relative to Three by subtraction. Use continuous geometry across assembled and detached flight. Scale base offsets with tight < normal < spread. Use bounded tuning for body-layer calibration. Document geometry provenance beside the table.

The [DCS controller documentation](https://www.digitalcombatsimulator.com/en/support/faq/1267/) gives category, variants and orientation. The [Black Shark 3 manual](https://www.digitalcombatsimulator.com/upload/iblock/ece/ak5ecs04jakt38ubluxzfjqpv5k3zp5p/DCS_BS3_Flight_Manual_EN.pdf#page=531) illustrates helicopter echelon and abreast layouts. Use conventional geometric estimates where those sources do not specify slot coordinates, and identify the estimates in the table documentation. The packed WB-B3 enum gives native variant selection, with no established exact flight offsets. Research exact values if a read-only DCS installation or authoritative formation definitions become available.

## Verification

1. Detached first. Exercise the normal radio and goal path with displaced Four, turning Three, and independent Two. In a mission-hook mock, verify the commanded correction points toward the rotating slot and leases expire. Exercise Three-only native comparison using ordinary dispatch.
2. Assembled. Check unique slots, both category lists, all spacing presets, orientation and relative offsets. Exercise assignments, rejoin, invalid samples, leader loss, stale sequences and transport retries. Run affected full checks, command map checks if grammar changes, and Lua 5.1 checks on the hook and embedded chunks.
3. Compare both using the same DCS mission and steering orders. Record relative-slot error, turn convergence, separation, rejoin and task overrides. Offline fixtures verify command paths and guidance math. DCS response to repeated waypoint changes and native detachment remain unmeasured. Keep the permanent controller decision open until those observations exist.

## Decisions Requiring User Input

None for the opt-in implementation. Decide whether to adopt either controller as the default after the comparison.
