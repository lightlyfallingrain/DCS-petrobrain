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

Goal Aligner · `d7f3542dfefd8528ea0c525f87f5805696336004` · **CONCERNS**

- E1, E4, E5. Sections 1–2 cover initial acquisition, stale evidence, the player as lead, same-actor Lua dispatch and continued enforcement across task changes. Verify the shared scan rules with a blocked sightline and a sight-only detection through an excluded optic.
- E2–E3. Section 3 respects [radio authority](../lua-radio-marks/command-alignment.md) but leaves the recall destination implicit. A heard “rejoin here” needs a fresh reported position at transmission. It guides search without live tracking or permission to follow. Test a moving lead, split frequencies and a missed recall after retuning.
- E2–E3. U5 could send a returning wingman straight to orbit after an unsuccessful search. Lack of evidence alone cannot establish distance. Preserve the location request and Four’s fallback before choosing the point on that path. Restoring Three after fallback remains open.
- U6 remains proposed. The plan explicitly bounds enforcement to Wingbrain control and identifies release to DCS on bridge expiry or shutdown.

Next action is to clarify both cases in the plan, then review proposed U5–U6 with the user.
