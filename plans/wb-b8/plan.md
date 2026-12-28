# WB-B8 cockpit mask

Architect reviewed revision `901b3a3336b34cfd4233b2ea645c46b2c1863726`. Verdict **READY FOR ALIGNMENT REVIEW**.

## Goal and acceptance

A wingman in the single-player DCS World simulation acquires visual observations only inside its cockpit envelope. The wingman's aircraft type selects the shared copilot profile. A missing type or profile uses the Mi-24P copilot mask. The envelope follows valid simulator pitch and bank, with a level fallback. Candidates within the envelope remain eligible for the existing statistical scan and sightline checks.

## Design

- Keep selection in the Wingbrain perception path. Resolve the copilot station from `OwnshipState.aircraft_type` once per fresh scan and read the shared `COCKPIT_MASKS` registry, using the Mi-24P copilot entry as the default. `Wingbrain.tick` already receives the wingman's roster unit type and supplies it to the scan.
- Keep the heading-based search extent and range weighting. After the cheap range and heading checks, use shared `body_relative_direction` and `is_visible` to gate fresh candidates before a random draw or sightline request. Validate pitch and bank as finite alongside heading.
- A deferred sightline answer completes the observation for its original scan pose, when the candidate passed the mask. Require mask clearance again on a fresh acquisition. The exact direction stays local to the mask gate. Player perception retains its station and unmasked fallback.

### Attitude through the existing mission telemetry poll

- In the mission telemetry Hook's existing live AI roster loop, read `Unit:getPosition()` with a protected call and derive pitch and bank in radians from its basis, using the formulas and signs in [attitude evidence](investigator.md). Omit unusable readings, including singular forward directions. Sample in the same scripting call and under the same model timestamp as velocity.
- Send an independent optional `wingman_attitude` companion in the existing UDP envelope. Follow the status framing with the census mission sequence followed by newline-separated `<hex UTF-8 unit name>|<pitch_rad>|<bank_rad>` rows. Reuse its caps of 16 rows, 512 hex characters per name, 12 sequence digits and 8192 bytes. Drop attitude first if the combined envelope would exceed the existing datagram limit.
- Decode the optional companion at the unit-velocity receiver and schema boundary. Reject malformed or duplicate names and nonfinite or out-of-range values (pitch within ±π/2, bank within ±π). Serialize accepted data under `wingman_attitude` as `{sequence, wingmen}` with per-name `pitch_rad` and `bank_rad` fields. Missing or invalid companions leave the existing snapshot and other companions usable. Older hooks and consumers retain the current wire rows.
- Wingbrain Manager resolves the pair for the current wingbrain's exact roster name. Require a matching census sequence and finite nonnegative model times within the existing velocity-to-world snapshot skew budget. When a roster start receipt time is known, require the attitude datagram receipt to be at or after it. Pass the optional pair into the wingman's tick for the current scan only, converting radians to degrees for `OwnshipState`. The unique world-object match remains the source of position and heading. A missing, stale or invalid pair uses both level defaults and is never carried into a later scan.

## Verification

Add deterministic offline coverage for blocked and clear views, a synthetic aircraft profile differing from the fallback, and unchanged sightline handling for eligible and deferred observations. Exercise pitch/bank and the type rule through a manager poll, including old feed fallback and mismatched or stale attitude. Exercise Lua basis signs and datagram framing through the existing Hook test, plus receiver parsing, malformed companion isolation and old-wire compatibility. Run aircraft-layer and body-layer verify and full tests. The DCS API and sign conversion have documentation and synthetic evidence. Live pose alignment and bridge cost remain unmeasured.

## Decisions Requiring User Input

**Answered**

- **U1** Use the wingman's type-specific mask and default to the Mi-24P copilot mask when the type has no profile, as requested. WB-B8 identifies the copilot profile.
- **U2** Use DCS wingman pitch and bank when available, as requested. Use the existing level defaults when no valid pair is available.
