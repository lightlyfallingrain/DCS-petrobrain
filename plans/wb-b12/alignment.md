# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `2aa053ec2fc879c5a1c3002bc5c2ef03aafae662` · **ALIGNED** for revised planning

The player should see wingmen search, ask for help identifying their lead and rejoin believably.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first, including explicit Wingbrain assignments across modes. U6 is accepted. Hand control back to DCS when Wingbrain shuts down or the command bridge expires.

- E1. Formation and rejoin require the follower’s own visual identification of its lead. On loss, turn toward the expected position. Resume on reacquisition.
- E2. If the search fails, request the lead’s location. Three answers Four. Petrovich answers for One to Two, Three or a reassigned Four. The requester acknowledges and flies toward the reported position. Four switches to One after a bounded search and an unanswered request to Three. Four’s receipt determines success independently of player playback.
- E3. Only a received player rendezvous command sends an addressed aircraft or element to a waypoint or mark. Task completion, separation or a stored point alone cannot start that trip. Orbit there until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The affected wingman’s Lua rules handle no-visual. Direct actions affect only that wingman. Commands to others require radio reception. E1 holds even if Lua fails.
- E5. The user requires the same detection rules for lead visibility as for scanning, including line of sight. Only eyes and binoculars qualify.
- E6. While still closing on One or Two, Four immediately flies to Three if Four sees and identifies Three. Once established with One or Two, Four stays in formation while Three is rejoining. Switch to Three when Three has actually joined and Four has visual contact with Three. No further player order is required.
- E7. If the wingman cannot find or distinguish its lead, Lua may request a signal flare over radio. On receipt, the Mi-24 or Mi-8 lead’s checked effector fires one player-visible flare in DCS and registers a matching simulated flare for Wingbrain. The lead radios its color. Each observer detects the simulated cue with eyes or binoculars when weather and line of sight permit. A matching sighting helps locate or distinguish the aircraft. E1 still applies.

## Plan check

Goal Aligner · `2aa053ec2fc879c5a1c3002bc5c2ef03aafae662` · **CONCERNS** pending revision

- E1, E5, E7. Sections 1 and 3 preserve ambiguity until the aircraft is visually identified. A hidden aircraft can remain unseen behind a visible flare.
- E4, E7. Section 3 and U7 need the player-visible DCS launch. Verify presentation separately. Detection works independently of DCS flare export. Keep requests bounded and verify one launch, one matching cue and consistent radio color across retries.

Next action is to revise the effector design and recheck E7.
