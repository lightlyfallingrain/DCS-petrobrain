# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `63ebdebb7189882a3fa712f237e30f81391dc277` · **ALIGNED** for revised planning

The player should see a separated wingman search for its lead, hear a credible exchange when help is needed, and know where to find a returning element.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first, including explicit Wingbrain assignments across modes. WB-B11’s native comparison and permanent default remain open.

- E1. Each follower needs its own visual contact with its actual lead to fly formation or complete a rejoin. Losing sight interrupts formation. Turn toward the expected position. Seeing the lead again restores ordinary formation or rejoin without an unnecessary call.
- E2. If the search fails, request the lead’s location. Three answers Four. Petrovich answers for One to Two, Three or a reassigned Four. The requester acknowledges and flies toward the reported position. Four switches to One after a bounded search and an unanswered request to Three. Four’s receipt determines success independently of player playback.
- E3. Only a received player rendezvous command sends an addressed aircraft or element to a waypoint or mark. Task completion, separation or a stored point alone cannot start that trip. Orbit there until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The affected wingman’s Lua rules receive a no-visual trigger and choose its response. Direct actions affect only that wingman. Commands to others require radio reception. E1 remains enforced even if the handler is absent or fails.
- E5. The user requires the same detection rules for lead visibility as for scanning, including line of sight. Only eyes and binoculars qualify.
- E6. While still closing on One or Two, Four immediately flies to Three if Four sees and identifies Three. Once established with One or Two, Four stays in formation while Three is rejoining. Switch to Three when Three has actually joined and Four has visual contact with Three. No further player order is required.

## Plan check

Goal Aligner · `f96ca1dfae6ba67f613ac2b240d0ab7d77d83a69` · **ALIGNED** for user review

- E2–E3. Section 3 preserves One as automatic fallback and requires addressed [radio reception](../lua-radio-marks/command-alignment.md) of the player’s rendezvous order. Tests cover a stored point, a missed order and retuning.
- E1, E4–E6. Sections 1 and 4 let Four see Three while following temporary lead One or Two. Lua switches immediately while closing. Stable slot position and matched motion distinguish established formation. Four then waits for its own visual evidence of Three settling into formation before switching. This works across split frequencies without access to Three’s private orders.
- U6 proposes release to DCS on bridge expiry or shutdown, ending Wingbrain’s visual enforcement.

Next action is user review of U6 before implementation.
