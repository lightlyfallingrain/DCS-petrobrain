# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `16adad2ee4238512f60e27c20726a42919d17959` · **ALIGNED** for planning

The player should see a separated wingman search for its lead, hear a credible exchange when help is needed, and know where to find a returning element.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first. This includes explicit Wingbrain lead or slot assignments across modes. Native DCS formation stays available for WB-B11’s pending comparison.

- E1. Each follower needs its own visual contact with its actual lead to fly formation or complete a rejoin. Losing sight interrupts formation. Turning toward the expected position and seeing the lead again restores ordinary formation or rejoin without an unnecessary call.
- E2. If the search fails, the follower requests the lead’s location. Three answers Four while leading it. Petrovich answers for One when Two, Three or a reassigned Four follows One. The requester acknowledges and flies toward the reported position. Visual acquisition still governs completion.
- E3. The player can designate a waypoint or mark. An aircraft or element finishing a task out of range of its lead travels there and orbits until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The user requires a no-visual trigger for Lua rules. The affected wingman’s `wingman` handler chooses its response. Direct actions affect only that wingman. Commands to others require radio reception. E1 remains enforced even if the handler is absent or fails.

### Evidence and consequential choices

- E1. WB-B11’s opt-in controller is integrated and verified offline. The Lua API permits leads outside the flight. Define what happens when such a lead cannot answer. A native handoff during search could defeat E1.
- E1–E2. The user chose fallback to One after Four’s bounded search and unanswered request to Three. Four’s receipt of Three’s reply determines success independently of player playback. Cover first acquisition without a prior estimate and a lead moving after reporting. An unseen lead’s live position cannot supply the search direction.
- E2–E3. [Radio requirements E5–E7](../lua-radio-marks/command-alignment.md) apply to requests, replies, designations and recalls. Only addressed recipients who heard the call act or learn. Tuning in later cannot recover it. Each wingman transmits on its own frequency. Three and Four can exchange positions outside player earshot. Player tuning governs audible speech independently of peer action. Never synthesize the player’s voice. A follower seeing its lead turn gains no new order.
- E3. Distinguish temporary occlusion from being out of range using information available to the crew. Specify when the point takes precedence over a location request, who receives a designation and how a direct recall overrides waiting. Preserve deliberate detach and explicit hold as inferred continuity with the existing rules API. For a returning element, test Three seeking One while Four can still see Three.

Next action is a conditional plan identifying proposed choices for user review before implementation.
