# Retiring superseded Lua actions

Architect reviewed `b4ebd14cfdb2e63af6661e1ad437e0d4642308f0`. **READY FOR IMPLEMENTATION** against the [aligned outcomes](alignment.md).

## Coordinates and navigation

- Remove `mark.from_mark`, `mark.from_waypoint`, `mark.fly_to` and `waypoint.fly_to` from the action registry, operation records and runtime closures. The shipped rules already use `mark.get` or `waypoint.get` with `coord:translate` and `mark.add(..., nil, "offset")`, or `flight.fly_to(coord, label)`. Remove `CrewConsole.fly_to_mark` and the numbered fallback fields in `MarkFlightGoal` after converting tests to explicit arrival labels. Keep the existing steering, tuning, provenance and refusal paths. Simplify the ownship offset closure once the two indexed callers are gone.
- Remove the now-unused `tools.mark_exists` formatting helper. Keep the checked `mark.exists` query, which can find an indexed entry without a position, and use `tools.get_point` when coordinates are needed. Ownship at PTT release, belief-selected targets, shortened snail references and mark transmissions have distinct semantics. Keep them. The recent cockpit migration already removed its old sequence engine. The wingman hold and zigzag rules use live goals and triggers, so neither has an equivalent compatibility wrapper to remove.

## Radio and formation

- Remove `wingman.set_radio_channel`, its scoped callback and the `on_sent` retune hook. In the reply scheduler retain transmission accounting and reply order, successful correlated playback, replacement and cancellation, and existing report callbacks. Remove only the unused transmission callback result. Custom radio rules compose `radio.after_readback`, `radio.channel_frequency` and `radio.set_frequency`; migrate custom-rule tests to that path and keep error, dispatch isolation and timing coverage.
- Consolidate the public preset setters into `wingman.set_formation(shape [, spacing [, delivery]])`. Omitted or `"queued"` keeps current queue/coalescing, state and refusal behavior. `"immediate"` uses the existing live radio capability, preserving its `requested` result, scope/refusal/readback determinations, one-attempt limit and native transport acknowledgement. Reject unknown delivery values. Migrate the shipped native rule and custom immediate callers, removing the separate `wingman.request_formation` registry entry. Keep the existing lock, revision and admission paths for the two delivery modes. The immediate executor remains an internal operation.
- Keep Mode 1's explicit Flight call and per-receiver `formation_layout`/`set_formation_offset`, including Four following Three. Its setter does not express a shared preset, alternate lead or vertical position, so keep the independent setters and readers that do.

## Verification

- Implement against the scan-integrated baseline. Remove retired API entries and stale references in live docs. Add concise migration examples to the Lua guide, update WB-B3 for the unified setter, and refresh the command map. Spoken patterns and fixture registrations should stay identical.
- Exercise existing coordinate rules and arrival behavior in both modes, waypoint zero, missing positions, mark provenance and precision, and refusal without controls. Migrate coverage of removed wrappers to their replacement, retaining regression tests for distinct behavior.
- Exercise shipped Mode 0/2 native requests with full/partial/numbered reception and transport refusal, queued coalescing and concurrent supersession, Mode 1 partial assignments and pairing, and custom retune only after its sender's playback. Run Lua checks, command map, acceptance ledger and affected subproject checks.

## Decisions Requiring User Input

**Answered.**

- **U2 Answered.** Remove APIs and dead Python wrappers whose capabilities generalized actions cover. Preserve spoken behavior and distinct execution capabilities.

Next action is implementation after the scan batch integrates.
