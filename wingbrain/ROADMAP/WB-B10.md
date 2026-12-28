# WB-B10 — Wingbrain response to fire on escorted units

- [ ] **WB-B10 — Wingbrain response to fire on escorted units** #status/open

Use [BL-B185](../../body-layer/ROADMAP/BL-B185.md) for the visual
`incoming-fire-escort` trigger and the shared radio warning. Resolve the
protected unit from the current escort or [[WB-B4]] Cover Me assignment.

Automatically watch and target the shooter when an escorted or covered
unit comes under fire. If the protected unit is the current Cover Me
recipient, engage the shooter. Otherwise ask the player as flight lead,
`<lead callsign> <own callsign> request permission to engage <what> <where>`.

“Engage” or “approved” authorizes engagement of the requested target.
“Denied” clears that target and keeps it watched.

Resolve the case where the covered aircraft is also in the same flight.
Flight classification takes precedence for the warning. Decide whether
the Cover Me assignment also enables engagement independently of the
warning classification, while retaining one radio warning.
