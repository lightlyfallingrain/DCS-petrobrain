# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `70b6c020399131557497e15a52644f1c708e8d2e` · **ALIGNED** for revised planning

The player should see wingmen search, ask for help identifying their lead and rejoin believably.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first, including explicit Wingbrain assignments across modes. U6 is accepted. Hand control back to DCS when Wingbrain shuts down or the command bridge expires.

- E1. Formation and rejoin require the follower’s own visual identification of its lead. On loss, turn toward the expected position. Resume on reacquisition.
- E2. If the search fails, request the lead’s location. Three answers Four. Petrovich answers for One to Two, Three or a reassigned Four. The requester acknowledges and flies toward the reported position. Four switches to One after a bounded search and an unanswered request to Three. Four’s receipt determines success independently of player playback.
- E3. Only a received player rendezvous command sends an addressed aircraft or element to a waypoint or mark. Task completion, separation or a stored point alone cannot start that trip. Orbit there until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The affected wingman’s Lua rules handle no-visual. Direct actions affect only that wingman. Commands to others require radio reception. E1 holds even if Lua fails.
- E5. The user requires the same detection rules for lead visibility as for scanning, including line of sight. Only eyes and binoculars qualify.
- E6. While still closing on One or Two, Four immediately flies to Three if Four sees and identifies Three. Once established with One or Two, Four stays in formation while Three is rejoining. Switch to Three when Three has actually joined and Four has visual contact with Three. No further player order is required.
- E7. Each capable Mi-24 or Mi-8 carries eight signal flares, two each of red, green, yellow and white. If the wingman cannot find or distinguish its lead, Lua may request one over radio. The lead’s checked effector uses one color for the player-visible DCS flare, simulated cue and radio report. Each observer detects the cue with eyes or binoculars when weather and line of sight permit. Match the color seen to the color heard during the active request. E1 still applies.

## Plan check

Goal Aligner · `5fcc0e5e72c7b58e1ec7f5cfb6f3615a40c37469` · **ALIGNED** for user review

- E1, E5, E7. Sections 1 and 3 preserve ambiguity among same-color cues and require an independent aircraft sighting. Detection uses the simulated flare without DCS export.
- E2, E4, E7. Section 3 and U7 use one stocked color across launch, cue and report. Acceptance spends one flare once. Planned checks cover separate aircraft, two per color, eight total, retries, rejection and mission reset. Empty stock preserves position recovery. Section 2 honors U6.

Next action is user review. Live DCS presentation remains unverified for player and AI leads.
