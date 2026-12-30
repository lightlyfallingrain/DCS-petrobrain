# Lua flight unit IDs

## Goal check

Goal Aligner reviewed `fe2fad28819ee69ff7c955305adf6ae59d729bc4`. Verdict **ALIGNED**.

The user wants rules to identify the player aircraft and associate each wingbrain aircraft with the correct flight member. This lets a rule match an aircraft to its flight role without guessing from group order.

- **E1** A rule can read the player aircraft’s DCS unit ID, including on solo flights.
- **E2** A rule can enumerate every running wingbrain’s unit ID paired with its actual flight number. A human slot or lost wingman can leave a gap. Surviving members keep their numbers.
- **E3** Inferred from current-flight identity, missing data and mission transitions must never yield a fabricated or previous mission’s ID. An unavailable player ID can read as nil and unknown member IDs can be absent.

For E1 and E2, interpreting “unit id” as `Unit:getID()` follows the DCS probe in `aircraft-layer/research/2026-10-06-unit-id-join-results.md`. Export object IDs differed in all 82 comparisons. For E2 and E3, WB-2 and `WingbrainManager.poll` distinguish active wingbrains from other members of the census. Flight identity belongs in read-only rule queries, outside contact belief and control.

The proposed player parameter and fresh numeric flight-number map satisfy these expectations. API names and missing-value conventions are inferred details. No outstanding user decision. Next, design the roster and Lua integration with offline coverage for these cases.
