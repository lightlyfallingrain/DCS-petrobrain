# WB-B3 formation radio command

Architect reviewed revision `cea4b8f5dc54d73f74a5e9c3acc64928f8627c13`. Verdict **READY FOR ALIGNMENT REVIEW**.

## Goal and acceptance

The player can use the full-trigger Wingbrain radio to request a named DCS formation for their AI flight. `Flight, formation wedge` and the existing implicit flight address reach the same flight. A numbered call or a call heard by only part of the active flight cannot issue a formation request. A wingman who receives such an order can ask the player to call the whole flight. An empty recipient set has no readback. A successful readback acknowledges sending the named request. Simulator completion remains unconfirmed.

| Aircraft category | Spoken names with default spacing |
| --- | --- |
| Helicopter | wedge, echelon right, echelon left, front right, front left, column |
| Airplane | line abreast, trail, wedge, echelon right, echelon left, finger four, spread four |

Use the packed codes in [API evidence](investigator.md) with the documented default spacings. Specialized aircraft presets lack a general applicability contract. Spacing commands, per-unit formation, and maneuver completion feedback are outside WB-B3.

## Design

1. Register a finite formation slot in `wingman.lua`, with the same pattern-only rule approach as `wingman_status`. Dispatch the rule in `WingmanRadio` where `received.addressee`, actual radio recipients and current flight numbers are available. Accept only the complete nonempty set and a flight/default address. Match multiword names through the shipped matcher. Reject unknown or malformed slots defensively and keep radio replies in the existing responder path.
2. Add a flight-level manager method called by the radio dispatcher on the crew poll, after roster refresh. Reuse the aircraft client's existing `/command/wingman` transport and error contract. Send one `{kind: "formation", sequence, formation}` request. The schema validates the mission sequence and exact named formation and rejects per-wingman fields on this kind. Read back the request only as acknowledged when transport accepts it. Handle transport failure with an unable readback.
3. Route formation separately from the listener's per-number coalescing and goal bookkeeping. Keep the latest valid formation request for the active mission in each UDP drain. Resolve the current player group and compare it with the mission census group identity. Use the group aircraft category to select the finite Lua-local code and decline unsupported category/name pairs before calling `group:getController():setOption(AI.Option.Air.id.FORMATION, value)`. Construct the protected mission chunk from fixed code and an allowlisted selection. Keep the application independent of wingman task, steering, resends and release. A separate fly assignment still uses the existing rejoin path.
4. Add the supported phrase and category details to the local command map and stamp it with `command-map-check.py`. Record the supported scope, source references and live verification limit in the roadmap closure. Publication requires existing explicit authorization.

## Verification

- Body layer exercises shipped radio recognition, including a multiword slot, explicit and implicit whole-flight addressing, numbered and partial refusals, empty recipient handling and the one-message manager dispatch. Verify the existing readback and failed-send behavior.
- Aircraft layer checks schema/transport acceptance and rejection, then executes the actual listener and mission chunk with Lua 5.1 stubs. Verify both category mappings, unsupported name/category rejection, current mission and census guards, and coexistence with a wingman goal in the same frame without a formation-triggered reset or release.
- Run both subproject verify and full suites, Lua 5.1 syntax for the hook and embedded chunks, and the map freshness check. Live player-led formation response is unverified. Next action is goal-alignment review of the flight scope and readback.

## Decisions Requiring User Input

**Answered**

- **U1** Implement the WB-B3 formation radio request. The documented group option determines the flight-wide scope. Default spacing and the ordinary aircraft-category presets are inferred implementation choices.
