# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `16adad2ee4238512f60e27c20726a42919d17959` · **ALIGNED** for planning

The player should see a separated wingman search for its lead, hear a credible exchange when help is needed, and know where to find a returning element.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first, including explicit Wingbrain assignments across modes. WB-B11’s native comparison and permanent default remain open.

- E1. Each follower needs its own visual contact with its actual lead to fly formation or complete a rejoin. Losing sight interrupts formation. Turn toward the expected position. Seeing the lead again restores ordinary formation or rejoin without an unnecessary call.
- E2. If the search fails, request the lead’s location. Three answers Four. Petrovich answers for One to Two, Three or a reassigned Four. The requester acknowledges and flies toward the reported position. Four switches to One after a bounded search and an unanswered request to Three. Four’s receipt determines success independently of player playback.
- E3. The player can designate a waypoint or mark. An aircraft or element finishing a task out of range of its lead travels there and orbits until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The affected wingman’s Lua rules receive a no-visual trigger and choose its response. Direct actions affect only that wingman. Commands to others require radio reception. E1 remains enforced even if the handler is absent or fails.
- E5. The user requires the same detection rules for lead visibility as for scanning, including line of sight. Only eyes and binoculars qualify.

## Plan check

Goal Aligner · `dff3d015906cb63f5c48784b4d479d8bfca26984` · **ALIGNED** for user review

- E1, E5. Section 1 explains how the assignment identifies whom to seek. Only after a successful ordinary scan with eyes or binoculars and valid line of sight can a private identity match confirm the assigned lead. The verification cases cover lookalikes, reused identities and stale observations.
- E4. Sections 1–2 give Lua the affected wingman’s response and enforce visual admission independently across task changes and handler failures.
- E2–E3. Section 3 respects [radio authority](../lua-radio-marks/command-alignment.md). A heard “rejoin here” carries the lead’s fresh position at transmission. A moving lead can leave that location. The follower must acquire visual before joining.
- E2–E3. U5 proposes using the point after task completion when a usable estimate puts the lead beyond acquisition range. Unknown range preserves search, request and Four’s fallback. Restoring Three on a later explicit order remains proposed.
- U6 proposes release to DCS on bridge expiry or shutdown, ending Wingbrain’s visual enforcement.

Next action is user review of U5–U6 before implementation.
