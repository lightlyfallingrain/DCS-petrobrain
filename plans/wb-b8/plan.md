# WB-B8 cockpit mask

Architect reviewed revision `411a4b9966ebe62024bcc018447de1d8d8c3bec4`. Verdict **READY FOR IMPLEMENTATION**.

## Goal and acceptance

A wingman in the single-player DCS World simulation acquires visual observations only inside its cockpit envelope. The wingman's aircraft type selects the shared copilot profile. A missing type or profile uses the Mi-24P copilot mask. Candidates within the envelope remain eligible for the existing statistical scan and sightline checks.

## Design

- Keep selection in the Wingbrain perception path. Resolve the copilot station from `OwnshipState.aircraft_type` once per fresh scan and read the shared `COCKPIT_MASKS` registry, using the Mi-24P copilot entry as the default. `Wingbrain.tick` already receives the wingman's roster unit type and supplies it to the scan.
- Keep the heading-based search extent and range weighting. After the cheap range and heading checks, use shared `body_relative_direction` and `is_visible` to gate fresh candidates before a random draw or sightline request. Validate pitch and bank as finite alongside heading. The native wingman path uses level pitch and bank because its shipped world-object snapshot provides heading alone. Shared geometry can use measured attitude when supplied by a caller.
- A deferred sightline answer completes the observation for its original scan pose, when the candidate passed the mask. Require mask clearance again on a fresh acquisition. The exact direction stays local to the mask gate. Player perception retains its station and unmasked fallback.

## Verification

Add deterministic offline coverage for a blocked steep downward view and an eligible shallow view, with a synthetic copilot profile whose result differs from the fallback. Exercise type selection through the manager poll and check that a masked candidate skips the sightline callback. Cover deferred answers using existing sightline tests. Run body-layer verify and full tests.

## Decisions Requiring User Input

**Answered**

- **U1** Use the wingman's type-specific mask and default to the Mi-24P copilot mask when the type has no profile, as requested. WB-B8 identifies the copilot profile.
