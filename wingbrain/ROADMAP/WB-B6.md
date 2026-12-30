# WB-B6 — Evasive actions

- [ ] **WB-B6 — Evasive actions** #status/open

## Stage 1 — Stock DCS behavior

Use DCS-provided AI threat reactions. Verify which Mission Editor settings
Wingbrain can control and how they interact with its current flight tasks.
Expose Wingbrain control where DCS supports it.

## Stage 2 — Wingbrain behavior

The [Lua `fly-zigzag` helper](../../body-layer/config/rules/API.md#paramwingman_flight)
can run a timed manoeuvre when called from a wingman rule. Automatic activation
remains part of this stage.

Disable stock DCS evasion for each Wingbrain aircraft before enabling its
custom evasion. Verify that the DCS setting prevents stock reactions from
interfering with Wingbrain commands. Stage 2 requires that control.

Start the appropriate simulated response immediately on the wingman's
`incoming-fire-self` observation. Keep self warnings internal. An
incoming-fire radio warning addressed to the aircraft can also trigger a
response. Use the observation and radio contracts in
[BL-B185](../../body-layer/ROADMAP/BL-B185.md).

- **Tracers.** Make a prompt heading and altitude change, then alternate
  heading and altitude on a three-second simulator timer. Use simple DCS
  steering rules. Move away from the shooter toward safety or the flight
  lead, using terrain occlusion from the shooter where feasible. Stop
  zigzagging once outside the simulated engagement range, then rejoin.
- **SAM or AAM.** Deploy simulated countermeasures, descend quickly
  within the aircraft's in-game limits, and prioritize breaking DCS
  line of sight to the missile behind terrain or buildings. Move into
  cover at the highest permitted in-game speed, slow to remain in cover,
  and hold briefly after the threat clears before rejoining.
- **Both.** Prioritize missile occlusion and countermeasures. Continue
  the tracer zigzag wherever the steering can preserve cover.

For a SAM/AAM observation, deploy simulated countermeasures for each
Petrobrain- or Wingbrain-controlled aircraft assessed to be in the
missile path.
