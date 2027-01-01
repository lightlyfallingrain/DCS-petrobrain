# Lua unit visibility and detection

Role — Performance & Security
Revision — c2ad3c7c207a30e292c0e15647a019e127fcbf28
Verdict — APPROVED

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Performance — APPROVED

- Lua uses immutable snapshots and set membership. Wingman selection uses the bounded flight roster. Repeated queries do no I/O and queue no rays.
- Warm requests use remaining slots after ordinary work, with at most 12 rays per batch and one send per poll on the existing 0.2 s socket timeout. New ordinary work can supersede an outstanding warm-only batch. The reply ID rejects superseded results, and warm-only results leave ordinary fog data alone. Cache entries expire with sample age or endpoint removal. Association history retains current names and recently seen replacements.
- Synthetic Python cold polls with the identity join, cutover tracking and three wingmen averaged 2.91 ms for 404 candidates and 7.18 ms for 1,000. The Lua 5.1 mission-scripting chunk with stub simulator calls averaged 2.83 ms versus 0.74 ms at 404 objects, and 5.80 ms versus 1.93 ms at 1,000. The 1,000-object sample exceeded the optional companion size and preserved the base payload. The Hook polls once per second and records bridge cost. Simulator frame time and live network latency were outside these measurements.

## Security — APPROVED

- The ID companion uses the existing telemetry receiver and read endpoint. Decoding caps the field at 32 KiB and validates the name encoding and positive integral ID range. Duplicate associations are discarded. The sender drops the optional companion first at the UDP limit. The bounded ray request shape and coordinate validation are unchanged.
- The Lua binding accepts one valid mission ID during an active rule dispatch and returns a Boolean after the actor-scope check. Unit maps, geometry and internal state stay on the Python side. The sandbox and its instruction budget still apply.

Independently passed 128 body-layer tests for rule dispatch, acquisition and sightline behavior, and 29 aircraft-layer tests for telemetry parsing, loopback and optional field fallback. Verification was offline.

Next action — Independent DoD verification.
